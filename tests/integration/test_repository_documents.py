import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import Chunk, Document, Section
from packrag.db.repository import (
    SaveResult,
    chunk_id,
    document_id,
    save_document,
    section_id,
)
from packrag.ingest.chunking import chunk_document
from packrag.ingest.document import ParsedDocument
from packrag.ingest.html import parse_html
from packrag.ingest.pipeline import ingest_pack
from packrag.pack.loader import PackError
from packrag.pack.schema import Chunking
from tests.integration.helpers import FakeEmbedder

pytestmark = pytest.mark.integration

SAMPLE_HTML = Path(__file__).resolve().parents[1] / "fixtures" / "html" / "sample.html"
FETCHED_AT = datetime(2026, 12, 1, tzinfo=UTC)
URL = "https://example.org/page"
DEFAULT_CHUNKING = Chunking()


def page(body_text: str) -> ParsedDocument:
    html = (
        "<html><body><h1>Title</h1>"
        f"<p>{body_text}</p><h2>Part</h2><p>More text.</p></body></html>"
    )
    return parse_html(html.encode("utf-8"), [])


async def save(
    session: AsyncSession, parsed: ParsedDocument, chunking: Chunking = DEFAULT_CHUNKING
) -> SaveResult:
    chunks = chunk_document(
        parsed.text, parsed.sections, chunking.max_words, chunking.overlap_words
    )
    return await save_document(
        session, "test", URL, FETCHED_AT, parsed, chunks, chunking
    )


async def section_rows(session: AsyncSession, doc_id: uuid.UUID) -> list[Section]:
    result = await session.scalars(
        select(Section).where(Section.document_id == doc_id).order_by(Section.ordinal)
    )
    return list(result)


async def chunk_rows(session: AsyncSession, doc_id: uuid.UUID) -> list[Chunk]:
    result = await session.scalars(
        select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.start_char)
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
    assert await save(session, parsed) == "added"

    doc_id = document_id("test", URL)
    document = await session.get(Document, doc_id)
    assert document is not None
    assert document.text == parsed.text
    assert document.meta == {
        "normaliser_version": 2,
        "chunker_version": 1,
        "max_words": 200,
        "overlap_words": 40,
    }

    sections = await section_rows(session, doc_id)
    assert [section.heading for section in sections] == ["Title", "Part"]
    for ordinal, section in enumerate(sections):
        assert section.id == section_id(doc_id, ordinal)
        section_text = document.text[section.start_char : section.end_char]
        assert section_text.startswith(section.heading)


async def test_new_document_is_saved_with_its_chunks(session: AsyncSession) -> None:
    parsed = page("First version.")
    await save(session, parsed)

    doc_id = document_id("test", URL)
    chunks = await chunk_rows(session, doc_id)
    assert [chunk.text for chunk in chunks] == [
        "Title\nFirst version.",
        "Part\nMore text.",
    ]
    for ordinal, chunk in enumerate(chunks):
        assert chunk.id == chunk_id(doc_id, chunk.start_char, chunk.end_char)
        assert chunk.section_id == section_id(doc_id, ordinal)
        assert chunk.text == parsed.text[chunk.start_char : chunk.end_char]
        assert chunk.chunker_version == 1
        assert chunk.embedding is None


def test_chunk_id_never_changes() -> None:
    # Pinned, like document ids: a change here would give every chunk a new id.
    doc_id = document_id("health", URL)
    assert str(chunk_id(doc_id, 0, 10)) == "65dfb79d-418e-5dd8-b977-917e6b84265a"


async def test_same_text_is_left_unchanged(session: AsyncSession) -> None:
    parsed = page("First version.")
    await save(session, parsed)
    doc_id = document_id("test", URL)
    first_ids = [section.id for section in await section_rows(session, doc_id)]
    first_chunk_ids = [chunk.id for chunk in await chunk_rows(session, doc_id)]

    assert await save(session, parsed) == "unchanged"
    second_ids = [section.id for section in await section_rows(session, doc_id)]
    second_chunk_ids = [chunk.id for chunk in await chunk_rows(session, doc_id)]
    assert second_ids == first_ids
    assert second_chunk_ids == first_chunk_ids


async def test_changed_text_replaces_sections_and_their_chunks(
    session: AsyncSession,
) -> None:
    await save(session, page("First version."))
    doc_id = document_id("test", URL)

    new_version = page("Second, longer version.")
    assert await save(session, new_version) == "updated"

    document = await session.get(Document, doc_id)
    assert document is not None
    assert document.text == new_version.text
    sections = await section_rows(session, doc_id)
    assert [(s.start_char, s.end_char) for s in sections] == [
        (s.start, s.end) for s in new_version.sections
    ]
    chunks = await chunk_rows(session, doc_id)
    assert [chunk.text for chunk in chunks] == [
        "Title\nSecond, longer version.",
        "Part\nMore text.",
    ]
    # Old chunks were deleted together with their sections, none are left over.
    assert await count_rows(session, Chunk) == 2


async def test_changed_chunking_rebuilds_the_chunks(session: AsyncSession) -> None:
    parsed = page("One two three. Four five six. Seven eight nine.")
    await save(session, parsed)
    doc_id = document_id("test", URL)
    assert len(await chunk_rows(session, doc_id)) == 2

    small = Chunking(max_words=5, overlap_words=0)
    # Same text, new settings: the stored chunks no longer match pack.yaml.
    assert await save(session, parsed, small) == "updated"
    chunks = await chunk_rows(session, doc_id)
    assert [chunk.text for chunk in chunks] == [
        "Title\nOne two three.",
        "Four five six.",
        "Seven eight nine.",
        "Part\nMore text.",
    ]
    document = await session.get(Document, doc_id)
    assert document is not None
    assert document.meta["max_words"] == 5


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

    await ingest_pack(session, pack_dir, FakeEmbedder())
    first_ids = [
        section.id for section in await section_rows(session, document_id("demo", URL))
    ]
    await ingest_pack(session, pack_dir, FakeEmbedder())
    second_ids = [
        section.id for section in await section_rows(session, document_id("demo", URL))
    ]

    assert await count_rows(session, Document) == 1
    # 4, not 6: the pack's skip_headings removed "References" and its sub-heading.
    assert len(first_ids) == 4
    assert second_ids == first_ids
    assert (
        capsys.readouterr().out == f"added  3 chunks  {URL}\nembedded 3 chunks\n"
        f"unchanged  3 chunks  {URL}\nembedded 0 chunks\n"
    )


async def test_missing_snapshot_says_to_fetch_first(
    session: AsyncSession, tmp_path: Path
) -> None:
    pack_dir = make_snapshot_pack(tmp_path)
    shutil.rmtree(pack_dir / "snapshot")
    with pytest.raises(PackError, match="packrag fetch --pack demo"):
        await ingest_pack(session, pack_dir, FakeEmbedder())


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

    await ingest_pack(session, pack_dir, FakeEmbedder())
    await ingest_pack(session, pack_dir, FakeEmbedder())

    document = await session.get(Document, document_id("demo", uri))
    assert document is not None
    assert document.source_uri == uri
    assert document.title == "Sample Test"
    assert (
        capsys.readouterr().out == f"added  5 chunks  {uri}\nembedded 5 chunks\n"
        f"unchanged  5 chunks  {uri}\nembedded 0 chunks\n"
    )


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
        await ingest_pack(session, pack_dir, FakeEmbedder())
