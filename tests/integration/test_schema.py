import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from packrag.db.engine import make_session_factory
from packrag.db.models import Chunk, Document, Section

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_TEXT = "Testing glucose levels"


def run_alembic(database_url: str, *args: str) -> None:
    """Run the real `alembic` command, as you would by hand, against database_url."""
    env = {**os.environ, "PACKRAG_DATABASE_URL": database_url}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=REPO_ROOT, env=env, check=True
    )


async def public_table_names(engine: AsyncEngine) -> set[str]:
    async with engine.connect() as connection:
        result = await connection.scalars(
            text(
                "SELECT table_name FROM information_schema.tables"
                " WHERE table_schema = 'public'"
            )
        )
        return set(result)


async def vector_extension_installed(engine: AsyncEngine) -> bool:
    async with engine.connect() as connection:
        found = await connection.scalar(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        )
        return found is not None


async def add_document_with_chunk(session: AsyncSession, start: int, end: int) -> Chunk:
    document = Document(
        id=uuid.uuid4(),
        pack="test",
        source_uri="test://doc",
        title="Doc",
        text=SAMPLE_TEXT,
        content_hash="not-checked-here",
        fetched_at=datetime.now(UTC),
    )
    section = Section(
        id=uuid.uuid4(),
        document_id=document.id,
        start_char=0,
        end_char=len(SAMPLE_TEXT),
        heading="Testing",
        level=1,
        ordinal=0,
    )
    chunk = Chunk(
        id=uuid.uuid4(),
        document_id=document.id,
        section_id=section.id,
        start_char=start,
        end_char=end,
        text=SAMPLE_TEXT[start:end],
        chunker_version=1,
    )
    # Models have no relationship(), so the ORM does not know the insert order:
    # flush parents before children ourselves.
    for row in (document, section, chunk):
        session.add(row)
        await session.flush()
    return chunk


# Session scope: every alembic run is a new Python process, about 4 s on Windows,
# so upgrade once for the whole test run. Each test below leaves the DB at head.
@pytest.fixture(scope="session")
def migrated(test_database_url: str) -> str:
    run_alembic(test_database_url, "upgrade", "head")
    return test_database_url


async def test_downgrade_then_upgrade_round_trip(
    migrated: str, engine: AsyncEngine
) -> None:
    run_alembic(migrated, "downgrade", "base")
    # Alembic keeps its own bookkeeping table, empty, after a full downgrade.
    assert await public_table_names(engine) == {"alembic_version"}
    assert not await vector_extension_installed(engine)

    run_alembic(migrated, "upgrade", "head")
    assert await public_table_names(engine) == {
        "alembic_version",
        "documents",
        "sections",
        "chunks",
    }
    assert await vector_extension_installed(engine)


def test_models_match_migrations(migrated: str) -> None:
    # Fails when a model was changed without writing a migration for it.
    run_alembic(migrated, "check")


# The sessions below are never committed, so every inserted row is rolled back.
@pytest.mark.usefixtures("migrated")
async def test_tsv_is_generated_from_text(engine: AsyncEngine) -> None:
    async with make_session_factory(engine)() as session:
        chunk = await add_document_with_chunk(session, 0, len(SAMPLE_TEXT))
        tsv = await session.scalar(
            text("SELECT tsv::text FROM chunks WHERE id = :id"), {"id": chunk.id}
        )
    # Lowercased, stemmed words with their positions.
    assert tsv == "'glucos':2 'level':3 'test':1"


@pytest.mark.usefixtures("migrated")
async def test_empty_range_rejected(engine: AsyncEngine) -> None:
    async with make_session_factory(engine)() as session:
        with pytest.raises(IntegrityError, match="ck_chunks_valid_range"):
            await add_document_with_chunk(session, 5, 5)


@pytest.mark.usefixtures("migrated")
async def test_wrong_embedding_size_rejected(engine: AsyncEngine) -> None:
    async with make_session_factory(engine)() as session:
        chunk = await add_document_with_chunk(session, 0, len(SAMPLE_TEXT))
        # Raw SQL, so the database itself is tested, not the Python Vector type.
        with pytest.raises(DBAPIError, match="expected 384 dimensions"):
            await session.execute(
                text("UPDATE chunks SET embedding = '[1,2,3]' WHERE id = :id"),
                {"id": chunk.id},
            )
