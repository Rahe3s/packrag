"""Database engine and session factory, created by the caller and passed on, never global."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from packrag.config.settings import Settings


def make_engine(settings: Settings) -> AsyncEngine:
    # pre_ping swaps out pooled connections that died, e.g. after a Postgres restart.
    return create_async_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True
    )


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # Async sessions cannot reload expired attributes on access, so keep them after commit.
    return async_sessionmaker(engine, expire_on_commit=False)
