"""Find the chunks whose vectors are closest to a query vector."""

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import Chunk, Document
from packrag.retrieve.hit import Hit


async def dense_search(
    session: AsyncSession, pack: str, query_vec: list[float], k: int
) -> list[Hit]:
    # Without this, the HNSW index picks its nearest candidates from all packs
    # and the pack filter runs afterwards, so fewer than k rows can come back.
    # With it, the index keeps searching until k rows pass the filter.
    # LOCAL: the setting ends with the current transaction.
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))

    # <=> is cosine distance, the operator the index was built for.
    # Sorting by distance only: a second sort column would stop the index being used.
    distance = Chunk.embedding.cosine_distance(query_vec).label("distance")
    query = (
        select(Chunk.id, distance)
        .join(Document, Document.id == Chunk.document_id)
        .where(Document.pack == pack, Chunk.embedding.is_not(None))
        .order_by(distance)
        .limit(k)
    )
    rows = await session.execute(query)

    hits = []
    for position, row in enumerate(rows):
        # Cosine distance runs from 0 (same direction) to 2; this turns it
        # into cosine similarity, where higher is better.
        score = 1 - row.distance
        hits.append(Hit(chunk_id=row.id, score=score, rank=position + 1))
    return hits
