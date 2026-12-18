"""Read a pack's downloaded pages into the database, one document per page."""

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.repository import save_document
from packrag.ingest.html import parse_html
from packrag.pack.loader import PackError, load_pack


async def ingest_snapshot(session: AsyncSession, pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    snapshot_dir = pack_dir / "snapshot"
    manifest_file = snapshot_dir / "manifest.json"
    if not manifest_file.is_file():
        raise PackError(
            f"{manifest_file} not found: run `packrag fetch --pack {pack.name}` first"
        )
    manifest: list[dict[str, str]] = json.loads(
        manifest_file.read_text(encoding="utf-8")
    )

    for entry in manifest:
        html = (snapshot_dir / entry["file"]).read_bytes()
        parsed = parse_html(html, pack.parsing.skip_headings)
        fetched_at = datetime.fromisoformat(entry["fetched_at"])
        result = await save_document(
            session, pack.name, entry["url"], fetched_at, parsed
        )
        # One commit per page: if a later page fails, the earlier ones stay saved.
        await session.commit()
        print(f"{result}  {entry['url']}")
