"""Save parsed documents with their sections and chunks, with stable ids and change detection."""

import hashlib
import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import Chunk, Document, Section
from packrag.ingest.chunking import CHUNKER_VERSION, ChunkSpan
from packrag.ingest.document import NORMALISER_VERSION, ParsedDocument
from packrag.pack.schema import Chunking

# Never change this: every document id is derived from it, so a new value would
# give every stored document a new id.
ID_NAMESPACE = uuid.UUID("e570d637-0637-4ee8-bd4d-cc0c629da802")

SaveResult = Literal["added", "unchanged", "updated"]


def document_id(pack: str, source_uri: str) -> uuid.UUID:
    return uuid.uuid5(ID_NAMESPACE, f"{pack}:{source_uri}")


def section_id(document_id: uuid.UUID, ordinal: int) -> uuid.UUID:
    return uuid.uuid5(document_id, str(ordinal))


def chunk_id(document_id: uuid.UUID, start: int, end: int) -> uuid.UUID:
    # The chunker version is part of the id: new chunking rules give new chunks,
    # even where a range happens to be the same.
    return uuid.uuid5(document_id, f"{CHUNKER_VERSION}:{start}:{end}")


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def save_document(
    session: AsyncSession,
    pack: str,
    source_uri: str,
    fetched_at: datetime,
    parsed: ParsedDocument,
    chunks: list[ChunkSpan],
    chunking: Chunking,
) -> SaveResult:
    """Insert or replace one document with its sections and chunks; the caller commits."""
    doc_id = document_id(pack, source_uri)
    content_hash = text_hash(parsed.text)
    # Everything that decides how the stored rows look: if any of it changed,
    # the rows are rebuilt even when the text is the same.
    meta = {
        "normaliser_version": NORMALISER_VERSION,
        "chunker_version": CHUNKER_VERSION,
        "max_words": chunking.max_words,
        "overlap_words": chunking.overlap_words,
    }
    document = await session.get(Document, doc_id)

    if (
        document is not None
        and document.content_hash == content_hash
        and document.meta == meta
    ):
        return "unchanged"

    if document is None:
        result: SaveResult = "added"
        document = Document(id=doc_id, pack=pack, source_uri=source_uri)
        session.add(document)
    else:
        result = "updated"
        # Old offsets may be wrong for the new text or settings. The chunks of
        # these sections are deleted with them by the database (ON DELETE CASCADE).
        await session.execute(delete(Section).where(Section.document_id == doc_id))

    document.title = parsed.title
    document.text = parsed.text
    document.content_hash = content_hash
    document.fetched_at = fetched_at
    document.meta = meta
    # Models have no relationship(), so the ORM does not know the insert order:
    # write the document before its sections.
    await session.flush()

    for ordinal, section in enumerate(parsed.sections):
        session.add(
            Section(
                id=section_id(doc_id, ordinal),
                document_id=doc_id,
                start_char=section.start,
                end_char=section.end,
                heading=section.heading,
                level=section.level,
                ordinal=ordinal,
            )
        )
    # Sections before chunks, for the same reason as above.
    await session.flush()

    for chunk in chunks:
        session.add(
            Chunk(
                id=chunk_id(doc_id, chunk.start, chunk.end),
                document_id=doc_id,
                section_id=section_id(doc_id, chunk.section_ordinal),
                start_char=chunk.start,
                end_char=chunk.end,
                text=parsed.text[chunk.start : chunk.end],
                chunker_version=CHUNKER_VERSION,
            )
        )
    await session.flush()
    return result


async def chunks_without_embedding(
    session: AsyncSession, pack: str, limit: int
) -> list[Chunk]:
    query = (
        select(Chunk)
        .join(Document, Document.id == Chunk.document_id)
        .where(Document.pack == pack, Chunk.embedding.is_(None))
        .order_by(Chunk.id)
        .limit(limit)
    )
    result = await session.scalars(query)
    return list(result)
