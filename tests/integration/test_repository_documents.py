import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import Chunk, Document, Section
from packrag.db.repository import document_id, save_document, section_id
from packrag.ingest.document import ParsedDocument
from packrag.ingest.html import parse_html
from packrag.ingest.pipeline import ingest_pack
from packrag.pack.loader import PackError

pytestmark = pytest.mark.integration

SAMPLE_HTML = Path(__file__).resolve().parents[1] / "fixtures" / "html" / "sample.html"
FETCHED_AT = datetime(2026, 12, 1, tzinfo=UTC)
URL = "https://example.org/page"


def page(body_text: str) -> ParsedDocument:
    html = (
        "<html><body><h1>Title</h1>"
        f"<p>{body_text}</p><h2>Part</h2><p>More text.</p></body></html>"
    )
    return parse_html(html.encode("utf-8"), [])


async def section_rows(session: AsyncSession, doc_id: uuid.UUID) -> list[Section]:
    result = await session.scalars(
        select(Section).where(Section.document_id == doc_id).order_by(Section.ordinal)
    )
    return list(result)


async def count_rows(session: AsyncSession, model: type[Document | Chunk]) -> int:
    count = await session.scalar(select(func.count()).select_from(model))
    assert count is not None
    return count


def test_document_id_never_changes() -> None:
    # Pinned: if this fails, ID_NAMESPACE was changed and every stored id is wrong.
    assert str(document_id("health", URL)) == "ff7211e2-8fab-5401-a4c2-14b8f52b3e8e"
    assert document_id("policy", URL) != document_id("health", URL)


async def test_new_document_is_added_with_its_sections(session: AsyncSession) -> None:
    parsed = page("First version.")
    assert await save_document(session, "test", URL, FETCHED_AT, parsed) == "added"

    doc_id = document_id("test", URL)
    document = await session.get(Document, doc_id)
    assert document is not None
    assert document.text == parsed.text
    assert document.meta == {"normaliser_version": 1}

    sections = await section_rows(session, doc_id)
    assert [section.heading for section in sections] == ["Title", "Part"]
    for ordinal, section in enumerate(sections):
        assert section.id == section_id(doc_id, ordinal)
        section_text = document.text[section.start_char : section.end_char]
        assert section_text.startswith(section.heading)


async def test_same_text_is_left_unchanged(session: AsyncSession) -> None:
    parsed = page("First version.")
    await save_document(session, "test", URL, FETCHED_AT, parsed)
    first_ids = [
        section.id for section in await section_rows(session, document_id("test", URL))
    ]

    assert await save_document(session, "test", URL, FETCHED_AT, parsed) == "unchanged"
    second_ids = [
        section.id for section in await section_rows(session, document_id("test", URL))
    ]
    assert second_ids == first_ids


async def test_changed_text_replaces_sections_and_their_chunks(
    session: AsyncSession,
) -> None:
    await save_document(session, "test", URL, FETCHED_AT, page("First version."))
    doc_id = document_id("test", URL)
    first_section = (await section_rows(session, doc_id))[0]
    session.add(
        Chunk(
            id=uuid.uuid4(),
            document_id=doc_id,
            section_id=first_section.id,
            start_char=0,
            end_char=5,
            text="Title",
            chunker_version=1,
        )
    )
    await session.flush()

    new_version = page("Second, longer version.")
    assert (
        await save_document(session, "test", URL, FETCHED_AT, new_version) == "updated"
    )

    document = await session.get(Document, doc_id)
    assert document is not None
    assert document.text == new_version.text
    sections = await section_rows(session, doc_id)
    assert [(s.start_char, s.end_char) for s in sections] == [
        (s.start, s.end) for s in new_version.sections
    ]
    # The chunk pointed at an old section, so the database deleted it with it.
    assert await count_rows(session, Chunk) == 0


def make_snapshot_pack(tmp_path: Path) -> Path:
    pack_dir = tmp_path / "demo"
    (pack_dir / "snapshot").mkdir(parents=True)
    (pack_dir / "pack.yaml").write_text(
        "name: demo\nversion: '0.1.0'\ndescription: Test pack\n"
        "sources:\n  list_file: sources.txt\n"
        "parsing:\n  skip_headings: [References]\n",
        encoding="utf-8",
    )
    (pack_dir / "sources.txt").write_text(URL + "\n", encoding="utf-8")
    shutil.copy(SAMPLE_HTML, pack_dir / "snapshot" / "page.html")
    manifest = [
        {
            "url": URL,
            "file": "page.html",
            "fetched_at": "2026-12-01T10:00:00+00:00",
            "sha256": "not-checked-here",
        }
    ]
    (pack_dir / "snapshot" / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    return pack_dir


async def test_ingesting_twice_keeps_the_same_rows_and_ids(
    session: AsyncSession, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pack_dir = make_snapshot_pack(tmp_path)

    await ingest_pack(session, pack_dir)
    first_ids = [
        section.id for section in await section_rows(session, document_id("demo", URL))
    ]
    await ingest_pack(session, pack_dir)
    second_ids = [
        section.id for section in await section_rows(session, document_id("demo", URL))
    ]

    assert await count_rows(session, Document) == 1
    # 4, not 6: the pack's skip_headings removed "References" and its sub-heading.
    assert len(first_ids) == 4
    assert second_ids == first_ids
    assert capsys.readouterr().out == f"added  {URL}\nunchanged  {URL}\n"


async def test_missing_snapshot_says_to_fetch_first(
    session: AsyncSession, tmp_path: Path
) -> None:
    pack_dir = make_snapshot_pack(tmp_path)
    shutil.rmtree(pack_dir / "snapshot")
    with pytest.raises(PackError, match="packrag fetch --pack demo"):
        await ingest_pack(session, pack_dir)


async def test_folder_pack_is_ingested_by_its_file_path(
    session: AsyncSession, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pack_dir = tmp_path / "demo"
    (pack_dir / "source" / "guides").mkdir(parents=True)
    (pack_dir / "pack.yaml").write_text(
        "name: demo\nversion: '0.1.0'\ndescription: Test pack\n"
        "sources:\n  folder: source\n",
        encoding="utf-8",
    )
    shutil.copy(SAMPLE_HTML, pack_dir / "source" / "guides" / "sample.html")
    uri = "source/guides/sample.html"

    await ingest_pack(session, pack_dir)
    await ingest_pack(session, pack_dir)

    document = await session.get(Document, document_id("demo", uri))
    assert document is not None
    assert document.source_uri == uri
    assert document.title == "Sample Test"
    assert capsys.readouterr().out == f"added  {uri}\nunchanged  {uri}\n"


async def test_unsupported_file_in_folder_stops_ingest(
    session: AsyncSession, tmp_path: Path
) -> None:
    pack_dir = tmp_path / "demo"
    (pack_dir / "source").mkdir(parents=True)
    (pack_dir / "pack.yaml").write_text(
        "name: demo\nversion: '0.1.0'\ndescription: Test pack\n"
        "sources:\n  folder: source\n",
        encoding="utf-8",
    )
    (pack_dir / "source" / "notes.txt").write_text("hello", encoding="utf-8")
    with pytest.raises(PackError, match="notes.txt"):
        await ingest_pack(session, pack_dir)
