import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from packrag.db.models import Document

pytestmark = pytest.mark.integration

COUNT_DOCUMENTS = select(func.count()).select_from(Document)


async def test_committed_rows_never_leave_the_test(
    session: AsyncSession, engine: AsyncEngine
) -> None:
    session.add(
        Document(
            id=uuid.uuid4(),
            pack="test",
            source_uri="test://committed",
            title="Doc",
            text="Some text",
            content_hash="not-checked-here",
            fetched_at=datetime.now(UTC),
        )
    )
    await session.commit()

    # The test itself sees its committed row...
    assert await session.scalar(COUNT_DOCUMENTS) == 1

    # ...but a separate connection does not: the fixture's outer transaction
    # was never committed, and it is rolled back when the test ends.
    async with engine.connect() as other_connection:
        assert await other_connection.scalar(COUNT_DOCUMENTS) == 0
