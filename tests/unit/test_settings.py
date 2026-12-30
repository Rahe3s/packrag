from pathlib import Path

import pytest
from pydantic import ValidationError

from packrag.config.settings import Settings, get_settings

DB_URL = "postgresql+asyncpg://user:s3cret@localhost:5432/packrag"


def test_defaults() -> None:
    settings = Settings(_env_file=None, database_url=DB_URL)
    # HttpUrl adds the "/"
    assert str(settings.ollama_base_url) == "http://localhost:11434/"
    assert settings.ollama_model == "qwen3:4b"
    assert settings.openai_api_key is None
    assert settings.openai_model is None
    assert settings.log_level == "INFO"
    assert settings.environment == "dev"
    assert settings.model_cache_dir == Path(".cache/models")


def test_missing_database_url_fails() -> None:
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_openai_both_set_ok() -> None:
    settings = Settings(
        _env_file=None,
        database_url=DB_URL,
        openai_api_key="sk-test",
        openai_model="gpt-x",
    )
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "sk-test"
    assert settings.openai_model == "gpt-x"


def test_openai_neither_set_ok() -> None:
    settings = Settings(_env_file=None, database_url=DB_URL)
    assert settings.openai_api_key is None
    assert settings.openai_model is None


def test_openai_key_only_fails() -> None:
    with pytest.raises(ValidationError, match="PACKRAG_OPENAI_MODEL is missing"):
        Settings(_env_file=None, database_url=DB_URL, openai_api_key="sk-test")


def test_openai_model_only_fails() -> None:
    with pytest.raises(ValidationError, match="PACKRAG_OPENAI_API_KEY is missing"):
        Settings(_env_file=None, database_url=DB_URL, openai_model="gpt-x")


# setenv, not a keyword argument: env_ignore_empty only applies to env sources.
def test_empty_openai_model_counts_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PACKRAG_OPENAI_MODEL", "")
    settings = Settings(_env_file=None, database_url=DB_URL)
    assert settings.openai_model is None


def test_invalid_log_level_rejected() -> None:
    with pytest.raises(ValidationError, match="log_level"):
        Settings(_env_file=None, database_url=DB_URL, log_level="info")


def test_invalid_environment_rejected() -> None:
    with pytest.raises(ValidationError, match="environment"):
        Settings(_env_file=None, database_url=DB_URL, environment="staging")


def test_invalid_ollama_url_rejected() -> None:
    with pytest.raises(ValidationError, match="ollama_base_url"):
        Settings(_env_file=None, database_url=DB_URL, ollama_base_url="not a url")


def test_password_not_in_repr() -> None:
    settings = Settings(_env_file=None, database_url=DB_URL)
    assert "s3cret" not in repr(settings)
    assert "s3cret" not in str(settings)
    assert settings.database_url.get_secret_value() == DB_URL


def test_loads_from_prefixed_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PACKRAG_DATABASE_URL", DB_URL)
    monkeypatch.setenv("PACKRAG_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("PACKRAG_ENVIRONMENT", "test")
    monkeypatch.setenv("PACKRAG_MODEL_CACHE_DIR", "/models")
    settings = Settings(_env_file=None)
    assert settings.database_url.get_secret_value() == DB_URL
    assert settings.log_level == "DEBUG"
    assert settings.environment == "test"
    assert settings.model_cache_dir == Path("/models")


def test_unprefixed_env_var_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


# get_settings() takes no _env_file, so chdir to an empty dir where no .env exists.
def test_get_settings_cached(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PACKRAG_DATABASE_URL", DB_URL)
    get_settings.cache_clear()
    try:
        first = get_settings()
        assert get_settings() is first
        get_settings.cache_clear()
        assert get_settings() is not first
    finally:
        get_settings.cache_clear()
