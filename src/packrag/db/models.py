"""ORM models: a document holds the canonical text; sections and chunks are ranges into it."""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    SmallInteger,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 384  # BAAI/bge-small-en-v1.5

# Fixed constraint names, so migrations can always find and drop them by name.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Offsets are half-open [start_char, end_char), like Python slicing.
VALID_RANGE = "start_char >= 0 AND start_char < end_char"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # TEXT instead of VARCHAR: Postgres treats them the same and we never need a length limit.
    type_annotation_map = {str: Text}


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("pack", "source_uri"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    pack: Mapped[str]
    source_uri: Mapped[str]
    title: Mapped[str]
    text: Mapped[str]
    content_hash: Mapped[str]
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Not called "metadata": that name is reserved on SQLAlchemy models.
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")


class Section(Base):
    __tablename__ = "sections"
    # The unique (document_id, ordinal) index also serves lookups by document_id.
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal"),
        CheckConstraint(VALID_RANGE, name="valid_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    start_char: Mapped[int]
    end_char: Mapped[int]
    heading: Mapped[str]
    level: Mapped[int] = mapped_column(SmallInteger)
    ordinal: Mapped[int]


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        CheckConstraint(VALID_RANGE, name="valid_range"),
        # HNSW graph for nearest-neighbour search. Built for cosine distance, so
        # it is only used by queries that sort with the same operator, <=>.
        Index(
            "ix_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        # Inverted index (word -> rows) for full-text search on tsv.
        Index("ix_chunks_tsv", "tsv", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sections.id", ondelete="CASCADE"), index=True
    )
    start_char: Mapped[int]
    end_char: Mapped[int]
    # A copy of document.text[start_char:end_char], kept here for the generated tsv.
    text: Mapped[str]
    chunker_version: Mapped[int]
    # Empty until the chunk is embedded (B5).
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str | None]
    # Postgres fills and updates this itself whenever text changes.
    tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True)
    )
