"""The `packrag` command line: one subcommand per task, added step by step."""

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import AsyncEngine

from packrag.config.settings import Settings, get_settings
from packrag.db.engine import make_engine, make_session_factory
from packrag.embed.embedder import Embedder
from packrag.ingest.fetch import FetchError, fetch_pack, make_client
from packrag.ingest.pipeline import ingest_pack
from packrag.pack.loader import PackError, load_pack


def list_packs(packs_dir: Path) -> None:
    """Print one line per pack; loading each one also checks that it is valid."""
    if not packs_dir.is_dir():
        raise PackError(f"packs folder not found: {packs_dir.resolve()}")

    folders = sorted(packs_dir.iterdir())
    for folder in folders:
        if not folder.is_dir():
            continue
        pack = load_pack(folder)
        print(f"{pack.name}  {pack.version}  {pack.description}")


class DatabaseUnreachable(Exception):
    """Nothing answers at the database address, e.g. its container is stopped."""


async def check_database_reachable(engine: AsyncEngine, settings: Settings) -> None:
    try:
        async with engine.connect():
            pass
    except OSError as error:
        # Host and port only: the full URL contains the password.
        url = make_url(settings.database_url.get_secret_value())
        raise DatabaseUnreachable(
            f"cannot reach the database at {url.host}:{url.port}; "
            "is it running? Try `docker compose up -d`"
        ) from error


async def run_ingest(pack_dir: Path) -> None:
    settings = get_settings()
    engine = make_engine(settings)
    try:
        # Before the model loads, so a stopped database is reported at once.
        await check_database_reachable(engine, settings)
        embedder = Embedder(settings.model_cache_dir)
        async with make_session_factory(engine)() as session:
            await ingest_pack(session, pack_dir, embedder)
    finally:
        # Close the pooled connections before asyncio.run closes the event loop.
        await engine.dispose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="packrag")
    # A flag, not a setting: Settings needs a database URL, and listing packs must not.
    parser.add_argument("--packs-dir", type=Path, default=Path("packs"))

    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list-packs", help="list every pack and check that it loads")
    fetch = commands.add_parser(
        "fetch", help="download a pack's sources to its snapshot"
    )
    fetch.add_argument("--pack", required=True)
    ingest = commands.add_parser(
        "ingest", help="parse, chunk and store a pack's documents in the database"
    )
    ingest.add_argument("--pack", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command and return the exit code: 0 on success, 1 on a reported error."""
    # argparse itself exits with code 2 on wrong usage, and 0 after --help.
    args = build_parser().parse_args(argv)
    try:
        if args.command == "list-packs":
            list_packs(args.packs_dir)
        if args.command == "fetch":
            with make_client() as client:
                fetch_pack(args.packs_dir / args.pack, client)
        if args.command == "ingest":
            asyncio.run(run_ingest(args.packs_dir / args.pack))
    except (PackError, FetchError, DatabaseUnreachable) as error:
        # A clear one-line message for a problem the user can fix, not a traceback.
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
