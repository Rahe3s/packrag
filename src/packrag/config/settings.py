"""Application settings loaded from PACKRAG_* environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PACKRAG_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # .env.example ships "PACKRAG_OPENAI_MODEL=", which must mean unset
        extra="ignore",
    )

    database_url: SecretStr
    ollama_base_url: HttpUrl = HttpUrl("http://localhost:11434")
    ollama_model: str = "qwen3:4b"
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    environment: Literal["dev", "test", "prod"] = "dev"
    # Not the library's default (the system temp folder): Windows cleanup can
    # empty that, and every model would be downloaded again.
    model_cache_dir: Path = Path(".cache/models")

    @model_validator(mode="after")
    def check_openai_pair(self) -> "Settings":
        has_key = self.openai_api_key is not None
        has_model = self.openai_model is not None
        if has_key and not has_model:
            raise ValueError(
                "PACKRAG_OPENAI_API_KEY is set but PACKRAG_OPENAI_MODEL is missing."
            )
        if has_model and not has_key:
            raise ValueError(
                "PACKRAG_OPENAI_MODEL is set but PACKRAG_OPENAI_API_KEY is missing."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Load and validate settings once per process; reset with get_settings.cache_clear()."""
    return Settings()
