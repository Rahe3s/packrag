import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from packrag.db.engine import make_session_factory

pytestmark = pytest.mark.integration


async def test_session_runs_select_one(engine: AsyncEngine) -> None:
    session_factory = make_session_factory(engine)
    async with session_factory() as session:
        result = await session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1
