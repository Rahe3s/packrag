from packrag.config.settings import Settings
from packrag.db.engine import make_engine, make_session_factory

DB_URL = "postgresql+asyncpg://packrag:s3cret@localhost:5433/packrag"


# Creating an engine does not connect, so these tests need no database.
def test_engine_uses_url_from_settings() -> None:
    engine = make_engine(Settings(_env_file=None, database_url=DB_URL))
    assert engine.url.drivername == "postgresql+asyncpg"
    assert engine.url.host == "localhost"
    assert engine.url.port == 5433
    assert engine.url.database == "packrag"


def test_password_hidden_in_engine_url() -> None:
    engine = make_engine(Settings(_env_file=None, database_url=DB_URL))
    assert "s3cret" not in repr(engine.url)
    assert "s3cret" not in str(engine.url)


def test_session_factory_keeps_values_after_commit() -> None:
    engine = make_engine(Settings(_env_file=None, database_url=DB_URL))
    session_factory = make_session_factory(engine)
    assert session_factory.kw["expire_on_commit"] is False
