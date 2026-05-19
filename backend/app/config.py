"""Application configuration.

Single source of truth for env-driven defaults. Per-session settings (LLM
keys / models that user fills in the UI) live in the database session row,
**not** here — this module only provides the fallback defaults.
"""
from __future__ import annotations

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- LLM defaults (overridable per session via UI Settings panel) ---
    openai_text_api_key: str = ""
    openai_text_base_url: str | None = None
    openai_text_model: str = "gpt-4o-mini"

    openai_image_provider: str = "auto"  # auto | openai | minimax
    openai_image_api_key: str | None = None
    openai_image_base_url: str | None = None
    openai_image_model: str | None = None
    openai_image_size: str = "1024x1024"

    # --- Postgres ---
    pg_host: str = "127.0.0.1"
    pg_port: int = 5432
    pg_user: str = "postgres"
    pg_password: str = ""
    pg_database: str = "storybook_agent"
    pg_auto_create: bool = True

    # --- Server ---
    generated_dir: str = "./generated"
    port: int = 8000
    cors_origins: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def database_url(self) -> str:
        """async SQLAlchemy URL (postgresql+asyncpg)."""
        return (
            f"postgresql+asyncpg://{self.pg_user}:{self.pg_password}"
            f"@{self.pg_host}:{self.pg_port}/{self.pg_database}"
        )

    @property
    def admin_database_url(self) -> str:
        """URL to the default 'postgres' admin DB, used only to CREATE DATABASE."""
        return (
            f"postgresql+asyncpg://{self.pg_user}:{self.pg_password}"
            f"@{self.pg_host}:{self.pg_port}/postgres"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
