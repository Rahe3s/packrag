"""Save parsed documents and their sections, with stable ids and change detection."""

import hashlib
import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from packrag.db.models import Document, Section
from packrag.ingest.document import NORMALISER_VERSION, ParsedDocument

# Never change this: every document id is derived from it, so a new value would
# give every stored document a new id.
ID_NAMESPACE = uuid.UUID("e570d637-0637-4ee8-bd4d-cc0c629da802")

SaveResult = Literal["added", "unchanged", "updated"]


def document_id(pack: str, source_uri: str) -> uuid.UUID:
    return uuid.uuid5(ID_NAMESPACE, f"{pack}:{source_uri}")


def section_id(document_id: uuid.UUID, ordinal: int) -> uuid.UUID:
    return uuid.uuid5(document_id, str(ordinal))


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def save_document(
    session: AsyncSession,
    pack: str,
    source_uri: str,
    fetched_at: datetime,
    parsed: ParsedDocument,
) -> SaveResult:
    """Insert or replace one document and its sections; the caller commits."""
    doc_id = document_id(pack, source_uri)
    content_hash = text_hash(parsed.text)
    document = await session.get(Document, doc_id)

    if document is not None and document.content_hash == content_hash:
        return "unchanged"

    if document is None:
        result: SaveResult = "added"
        document = Document(id=doc_id, pack=pack, source_uri=source_uri)
        session.add(document)
    else:
        result = "updated"
        # Old offsets are wrong for the new text. The chunks of these sections
        # are deleted with them by the database (ON DELETE CASCADE).
        await session.execute(delete(Section).where(Section.document_id == doc_id))

    document.title = parsed.title
    document.text = parsed.text
    document.content_hash = content_hash
    document.fetched_at = fetched_at
    document.meta = {"normaliser_version": NORMALISER_VERSION}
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
    await session.flush()
    return result
