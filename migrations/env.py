"""Alembic environment: connects through packrag's own settings and engine."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from packrag.config.settings import get_settings
from packrag.db.engine import make_engine
from packrag.db.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def run_migrations(connection: Connection) -> None:
    # target_metadata lets autogenerate and `alembic check` compare the models to the DB.
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = make_engine(get_settings())
    async with engine.connect() as connection:
        await connection.run_sync(run_migrations)
    await engine.dispose()


# Offline mode (writing SQL instead of running it) is not used, so only online mode exists.
asyncio.run(run_async_migrations())
