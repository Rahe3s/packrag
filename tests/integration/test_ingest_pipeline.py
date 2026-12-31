import shutil
from pathlib import Path

import pytest
from pypdf import PdfWriter
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import Chunk, Document
from packrag.db.repository import document_id
from packrag.ingest.pipeline import ingest_pack
from packrag.pack.loader import PackError
from tests.integration.helpers import FakeEmbedder

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_PACK = REPO_ROOT / "packs" / "policy"
SAMPLE_HTML = REPO_ROOT / "tests" / "fixtures" / "html" / "sample.html"

# The invariant every later step relies on: a chunk is exactly its range of the
# document text. Postgres counts from 1, so start_char + 1.
CHUNK_TEXT_MISMATCHES = text(
    """
    SELECT count(*)
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE substring(d.text from c.start_char + 1 for c.end_char - c.start_char)
          <> c.text
    """
)
CHUNKS_OUTSIDE_THEIR_SECTION = text(
    """
    SELECT count(*)
    FROM chunks c JOIN sections s ON s.id = c.section_id
    WHERE s.document_id <> c.document_id
       OR c.start_char < s.start_char
       OR c.end_char > s.end_char
    """
)


def make_folder_pack(tmp_path: Path, chunking_yaml: str = "") -> Path:
    pack_dir = tmp_path / "demo"
    (pack_dir / "source").mkdir(parents=True)
    (pack_dir / "pack.yaml").write_text(
        "name: demo\nversion: '0.1.0'\ndescription: Test pack\n"
        "sources:\n  folder: source\n" + chunking_yaml,
        encoding="utf-8",
    )
    shutil.copy(SAMPLE_HTML, pack_dir / "source" / "a.html")
    return pack_dir


async def count_chunks(session: AsyncSession) -> int:
    count = await session.scalar(select(func.count()).select_from(Chunk))
    assert count is not None
    return count


async def chunk_ids(session: AsyncSession) -> list[str]:
    result = await session.scalars(select(Chunk.id).order_by(Chunk.id))
    return [str(chunk_id) for chunk_id in result]


async def test_policy_pack_chunks_match_the_document_text(
    session: AsyncSession,
) -> None:
    # The real pack: one DOCX and one PDF, so both loaders are checked end to end.
    await ingest_pack(session, POLICY_PACK, FakeEmbedder())

    assert await session.scalar(select(func.count()).select_from(Document)) == 2
    assert await count_chunks(session) == 19
    assert await session.scalar(CHUNK_TEXT_MISMATCHES) == 0
    assert await session.scalar(CHUNKS_OUTSIDE_THEIR_SECTION) == 0


async def test_ingesting_again_keeps_the_same_chunks(
    session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await ingest_pack(session, POLICY_PACK, FakeEmbedder())
    first_ids = await chunk_ids(session)
    capsys.readouterr()

    await ingest_pack(session, POLICY_PACK, FakeEmbedder())
    assert await chunk_ids(session) == first_ids
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == ["unchanged", "unchanged", "embedded"]
    assert lines[-1] == "embedded 0 chunks"


async def test_new_chunking_in_pack_yaml_rebuilds_the_chunks(
    session: AsyncSession, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pack_dir = make_folder_pack(tmp_path)
    await ingest_pack(session, pack_dir, FakeEmbedder())

    (pack_dir / "pack.yaml").write_text(
        "name: demo\nversion: '0.1.0'\ndescription: Test pack\n"
        "sources:\n  folder: source\n"
        "chunking:\n  max_words: 8\n  overlap_words: 3\n",
        encoding="utf-8",
    )
    await ingest_pack(session, pack_dir, FakeEmbedder())

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "added  5 chunks  source/a.html"
    assert lines[1] == "embedded 5 chunks"
    assert lines[2].startswith("updated  ")
    assert await count_chunks(session) > 5
    assert await session.scalar(CHUNK_TEXT_MISMATCHES) == 0
    assert await session.scalar(CHUNKS_OUTSIDE_THEIR_SECTION) == 0


async def test_unreadable_file_is_named_and_earlier_files_stay_saved(
    session: AsyncSession, tmp_path: Path
) -> None:
    pack_dir = make_folder_pack(tmp_path)
    # A page without any text, like a scanned PDF. Sorted after a.html.
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(pack_dir / "source" / "b.pdf")

    with pytest.raises(PackError, match="source/b.pdf: PDF has no text layer"):
        await ingest_pack(session, pack_dir, FakeEmbedder())
    saved = await session.get(Document, document_id("demo", "source/a.html"))
    assert saved is not None
