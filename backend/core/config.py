from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProviderName = Literal["gemini", "groq", "openrouter", "ollama"]
EmbeddingProviderName = Literal["local", "gemini"]
PDFEnginePreference = Literal["auto", "typst", "weasyprint"]


class Settings(BaseSettings):
    """Centralized application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "TailorCV API"
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost,https://localhost,capacitor://localhost"
    max_upload_size_mb: int = 10

    # LLM configuration
    llm_provider: LLMProviderName = "gemini"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"

    openrouter_api_key: str = ""
    openrouter_model: str = "google/gemma-4-31b-it:free"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    llm_timeout_seconds: float = 90.0
    llm_max_retries: int = 3

    # Embedding configuration
    embedding_provider: EmbeddingProviderName = "local"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    gemini_embedding_model: str = "gemini-embedding-001"

    # Export configuration
    pdf_engine: PDFEnginePreference = "auto"

    # Database configuration (SQLite fallback if DATABASE_URL is empty)
    database_url: str = Field(default="")
    sqlite_path: str = "tailorcv.db"

    # Optional Supabase Auth configuration
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    supabase_anon_key: str = ""
    supabase_publishable_key: str = ""

    @field_validator("cors_origins")
    @classmethod
    def _strip_cors(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return origins or ["http://localhost:3000"]

    @property
    def resolved_database_url(self) -> str:
        raw = self.database_url.strip()
        if not raw or raw.startswith("http://") or raw.startswith("https://") or "[YOUR-DATABASE-PASSWORD]" in raw:
            return f"sqlite:///./{self.sqlite_path}"
        if raw.startswith("postgres://"):
            return raw.replace("postgres://", "postgresql+psycopg://", 1)
        if raw.startswith("postgresql://") and "+" not in raw.split("://", 1)[0]:
            return raw.replace("postgresql://", "postgresql+psycopg://", 1)
        return raw

    @property
    def is_sqlite(self) -> bool:
        return self.resolved_database_url.startswith("sqlite")

    @property
    def supabase_auth_enabled(self) -> bool:
        return bool(self.supabase_url.strip() or self.supabase_jwt_secret.strip())

    @property
    def resolved_supabase_public_key(self) -> str:
        return self.supabase_publishable_key.strip() or self.supabase_anon_key.strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()
