"""Read a pack's documents into the database, whether they came from the web or a folder."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.repository import save_document
from packrag.ingest.chunking import chunk_document
from packrag.ingest.loaders import loader_for
from packrag.pack.loader import PackError, load_pack


@dataclass(frozen=True)
class SourceFile:
    # What a citation shows: the page URL, or the file's path inside the pack.
    uri: str
    path: Path
    fetched_at: datetime


def snapshot_files(pack_dir: Path, pack_name: str) -> list[SourceFile]:
    """The pages that `packrag fetch` saved, with the URL each one came from."""
    snapshot_dir = pack_dir / "snapshot"
    manifest_file = snapshot_dir / "manifest.json"
    if not manifest_file.is_file():
        raise PackError(
            f"{manifest_file} not found: run `packrag fetch --pack {pack_name}` first"
        )
    manifest: list[dict[str, str]] = json.loads(
        manifest_file.read_text(encoding="utf-8")
    )

    files = []
    for entry in manifest:
        fetched_at = datetime.fromisoformat(entry["fetched_at"])
        files.append(SourceFile(entry["url"], snapshot_dir / entry["file"], fetched_at))
    return files


def folder_files(pack_dir: Path, folder: Path) -> list[SourceFile]:
    """Every file under the pack's source folder, subfolders included."""
    files = []
    # Sorted, so documents are always ingested and printed in the same order.
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        # as_posix: the uri feeds the document id, which must not differ by OS.
        uri = path.relative_to(pack_dir.resolve()).as_posix()
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        files.append(SourceFile(uri, path, modified))
    return files


async def ingest_pack(session: AsyncSession, pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    if pack.sources.folder is not None:
        files = folder_files(pack_dir, pack.sources.folder)
    else:
        files = snapshot_files(pack_dir, pack.name)

    for source in files:
        loader = loader_for(source.path)
        try:
            parsed = loader(source.path.read_bytes(), pack.parsing.skip_headings)
        except ValueError as error:
            # A file the loader cannot read, such as a scanned PDF: the message
            # must say which file it was.
            raise PackError(f"{source.uri}: {error}") from error
        chunks = chunk_document(
            parsed.text,
            parsed.sections,
            pack.chunking.max_words,
            pack.chunking.overlap_words,
        )
        result = await save_document(
            session,
            pack.name,
            source.uri,
            source.fetched_at,
            parsed,
            chunks,
            pack.chunking,
        )
        # One commit per file: if a later file fails, the earlier ones stay saved.
        await session.commit()
        print(f"{result}  {len(chunks)} chunks  {source.uri}")
