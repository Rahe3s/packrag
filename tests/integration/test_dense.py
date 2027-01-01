import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import EMBEDDING_DIM, Chunk, Document, Section
from packrag.retrieve.dense import dense_search

pytestmark = pytest.mark.integration

QUERY = [1.0, 0.0] + [0.0] * (EMBEDDING_DIM - 2)


def vector(x: float, y: float) -> list[float]:
    """A vector in the plane of the first two axes, so angles are easy to see."""
    return [x, y] + [0.0] * (EMBEDDING_DIM - 2)


async def add_chunk(
    session: AsyncSession, pack: str, name: str, embedding: list[float] | None
) -> uuid.UUID:
    """One document with one section and one chunk, the smallest rows a search can find."""
    doc_id = uuid.uuid4()
    session.add(
        Document(
            id=doc_id,
            pack=pack,
            source_uri=name,
            title=name,
            text=name,
            content_hash="not used",
            fetched_at=datetime(2026, 12, 1, tzinfo=UTC),
        )
    )
    # No relationship() on the models, so flush each parent before its children.
    await session.flush()
    section_id = uuid.uuid4()
    session.add(
        Section(
            id=section_id,
            document_id=doc_id,
            start_char=0,
            end_char=len(name),
            heading=name,
            level=1,
            ordinal=0,
        )
    )
    await session.flush()
    chunk_id = uuid.uuid4()
    session.add(
        Chunk(
            id=chunk_id,
            document_id=doc_id,
            section_id=section_id,
            start_char=0,
            end_char=len(name),
            text=name,
            chunker_version=1,
            embedding=embedding,
        )
    )
    await session.flush()
    return chunk_id


async def test_closest_chunk_comes_first(session: AsyncSession) -> None:
    far = await add_chunk(session, "test", "far", vector(0, 1))
    exact = await add_chunk(session, "test", "exact", vector(1, 0))
    close = await add_chunk(session, "test", "close", vector(1, 1))

    hits = await dense_search(session, "test", QUERY, k=10)

    assert [hit.chunk_id for hit in hits] == [exact, close, far]
    assert [hit.rank for hit in hits] == [1, 2, 3]
    # Same direction, 45 degrees (cos = 0.707), 90 degrees.
    assert [hit.score for hit in hits] == pytest.approx([1.0, 0.7071, 0.0], abs=1e-4)


async def test_k_limits_the_number_of_hits(session: AsyncSession) -> None:
    exact = await add_chunk(session, "test", "exact", vector(1, 0))
    close = await add_chunk(session, "test", "close", vector(1, 1))
    await add_chunk(session, "test", "far", vector(0, 1))

    hits = await dense_search(session, "test", QUERY, k=2)

    assert [hit.chunk_id for hit in hits] == [exact, close]


async def test_chunks_of_other_packs_are_left_out(session: AsyncSession) -> None:
    close = await add_chunk(session, "test", "close", vector(1, 1))
    # A better match than anything in "test", but in another pack.
    await add_chunk(session, "other", "exact", vector(1, 0))

    hits = await dense_search(session, "test", QUERY, k=10)

    assert [hit.chunk_id for hit in hits] == [close]


async def test_chunks_without_a_vector_are_left_out(session: AsyncSession) -> None:
    close = await add_chunk(session, "test", "close", vector(1, 1))
    await add_chunk(session, "test", "not embedded yet", None)

    hits = await dense_search(session, "test", QUERY, k=10)

    assert [hit.chunk_id for hit in hits] == [close]


async def test_no_chunks_gives_no_hits(session: AsyncSession) -> None:
    assert await dense_search(session, "test", QUERY, k=10) == []
