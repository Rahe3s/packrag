import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import Chunk
from packrag.embed.embedder import EMBEDDING_MODEL, Embedder
from packrag.ingest import pipeline
from packrag.ingest.pipeline import ingest_pack
from tests.integration.helpers import FakeEmbedder

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_PACK = REPO_ROOT / "packs" / "policy"
SAMPLE_HTML = REPO_ROOT / "tests" / "fixtures" / "html" / "sample.html"
CACHE_DIR = REPO_ROOT / ".cache" / "models"


async def count_chunks_without_embedding(session: AsyncSession) -> int:
    count = await session.scalar(
        select(func.count()).select_from(Chunk).where(Chunk.embedding.is_(None))
    )
    assert count is not None
    return count


def last_line(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out.splitlines()[-1]


async def test_every_chunk_gets_a_vector_and_the_model_name(
    session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await ingest_pack(session, POLICY_PACK, FakeEmbedder())

    assert last_line(capsys) == "embedded 19 chunks"
    assert await count_chunks_without_embedding(session) == 0
    models = await session.scalars(select(Chunk.embedding_model).distinct())
    assert list(models) == [EMBEDDING_MODEL]


async def test_second_ingest_embeds_nothing(
    session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await ingest_pack(session, POLICY_PACK, FakeEmbedder())
    embedder = FakeEmbedder()
    await ingest_pack(session, POLICY_PACK, embedder)

    assert last_line(capsys) == "embedded 0 chunks"
    assert embedder.batch_sizes == []


async def test_stopped_run_is_finished_by_the_next_one(
    session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await ingest_pack(session, POLICY_PACK, FakeEmbedder())
    # As if the first run had stopped before embedding these 7 chunks.
    some_ids = select(Chunk.id).order_by(Chunk.id).limit(7).scalar_subquery()
    await session.execute(
        update(Chunk)
        .where(Chunk.id.in_(some_ids))
        .values(embedding=None, embedding_model=None)
    )

    await ingest_pack(session, POLICY_PACK, FakeEmbedder())
    assert last_line(capsys) == "embedded 7 chunks"
    assert await count_chunks_without_embedding(session) == 0


async def test_chunks_are_embedded_in_batches(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline, "EMBED_BATCH_SIZE", 5)
    embedder = FakeEmbedder()
    await ingest_pack(session, POLICY_PACK, embedder)
    assert embedder.batch_sizes == [5, 5, 5, 4]


async def test_only_the_ingested_pack_is_embedded(
    session: AsyncSession, tmp_path: Path
) -> None:
    await ingest_pack(session, POLICY_PACK, FakeEmbedder())
    await session.execute(update(Chunk).values(embedding=None, embedding_model=None))

    pack_dir = tmp_path / "demo"
    (pack_dir / "source").mkdir(parents=True)
    (pack_dir / "pack.yaml").write_text(
        "name: demo\nversion: '0.1.0'\ndescription: Test pack\n"
        "sources:\n  folder: source\n",
        encoding="utf-8",
    )
    shutil.copy(SAMPLE_HTML, pack_dir / "source" / "a.html")
    await ingest_pack(session, pack_dir, FakeEmbedder())

    # demo's 5 chunks were embedded; policy's 19 were left alone.
    assert await count_chunks_without_embedding(session) == 19


@pytest.mark.slow
async def test_real_vectors_find_the_matching_chunk(session: AsyncSession) -> None:
    embedder = Embedder(CACHE_DIR)
    await ingest_pack(session, POLICY_PACK, embedder)

    query = embedder.embed_query("How many days of annual leave do I get?")
    nearest = await session.scalar(
        select(Chunk.text).order_by(Chunk.embedding.cosine_distance(query)).limit(1)
    )
    # Proves each vector was stored on its own chunk, not shifted to another.
    assert nearest is not None
    assert nearest.startswith("Annual leave")
