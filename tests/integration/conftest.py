import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from packrag.config.settings import Settings
from packrag.db.engine import make_engine

# Read at import time, before the autouse fixture in tests/conftest.py removes
# every PACKRAG_* variable. The default is the docker-compose database.
TEST_DATABASE_URL = os.environ.get(
    "PACKRAG_TEST_DATABASE_URL",
    "postgresql+asyncpg://packrag:packrag@localhost:5433/packrag",
)


# One engine per test: an async engine belongs to the event loop it was created
# on, and pytest-asyncio gives every test a new loop.
@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    settings = Settings(_env_file=None, database_url=TEST_DATABASE_URL)
    engine = make_engine(settings)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except OSError:
        # Only "cannot reach the server" skips; a wrong password still fails.
        await engine.dispose()
        pytest.skip("Postgres is not reachable; start it with `docker compose up -d`")
    yield engine
    await engine.dispose()
