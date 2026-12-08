import asyncio
import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from packrag.config.settings import Settings
from packrag.db.engine import make_engine
from tests.integration.helpers import run_alembic

# Read at import time, before the autouse fixture in tests/conftest.py removes
# every PACKRAG_* variable. The default is a separate database on the
# docker-compose server, because migration tests drop every table.
# 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and waits
# about 2 s per connection before falling back.
TEST_DATABASE_URL = os.environ.get(
    "PACKRAG_TEST_DATABASE_URL",
    "postgresql+asyncpg://packrag:packrag@127.0.0.1:5433/packrag_test",
)
# Set to "1" in CI: there a missing database is a broken setup, not a laptop
# without Docker, so it must fail instead of skip.
REQUIRE_DB = os.environ.get("PACKRAG_TEST_REQUIRE_DB") == "1"


async def create_database_if_missing(database_url: str) -> None:
    url = make_url(database_url)
    # CREATE DATABASE cannot run inside a transaction, and must be sent while
    # connected to another database, here the server's default "postgres".
    server = create_async_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    try:
        async with server.connect() as connection:
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url.database},
            )
            if not exists:
                await connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        await server.dispose()


# Session scope, so the check and the CREATE DATABASE happen once per test run.
# A plain function with asyncio.run, because no test event loop exists yet here.
@pytest.fixture(scope="session")
def test_database_url() -> str:
    try:
        asyncio.run(create_database_if_missing(TEST_DATABASE_URL))
    except OSError:
        # Only "cannot reach the server" skips; a wrong password still fails.
        if REQUIRE_DB:
            pytest.fail("PACKRAG_TEST_REQUIRE_DB=1 but Postgres is not reachable")
        pytest.skip("Postgres is not reachable; start it with `docker compose up -d`")
    return TEST_DATABASE_URL


# Session scope: every alembic run is a new Python process, about 4 s on Windows,
# so upgrade once for the whole test run. Tests must leave the DB at head.
@pytest.fixture(scope="session")
def migrated(test_database_url: str) -> str:
    run_alembic(test_database_url, "upgrade", "head")
    return test_database_url


# One engine per test: an async engine belongs to the event loop it was created
# on, and pytest-asyncio gives every test a new loop.
@pytest.fixture
async def engine(test_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = make_engine(Settings(_env_file=None, database_url=test_database_url))
    yield engine
    await engine.dispose()


# `migrated` is a parameter only so the tables exist before the test starts.
@pytest.fixture
async def session(engine: AsyncEngine, migrated: str) -> AsyncIterator[AsyncSession]:
    async with engine.connect() as connection:
        transaction = await connection.begin()
        # With "create_savepoint", commit() inside the test only releases a
        # SAVEPOINT. The outer transaction is rolled back below, so nothing the
        # test wrote survives, even rows it committed.
        session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        yield session
        await session.close()
        await transaction.rollback()
