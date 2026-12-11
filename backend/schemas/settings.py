from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from schemas.resume import ResumeSchema


class ProviderOption(BaseModel):
    id: Literal["gemini", "groq", "openrouter", "ollama"]
    label: str
    default_model: str
    suggested_models: list[str]
    configured_in_env: bool
    requires_api_key: bool
    base_url: str | None = None


class RuntimeSettingsOut(BaseModel):
    default_provider: str
    default_embedding_provider: str
    default_pdf_engine: str
    typst_available: bool
    weasyprint_available: bool
    supabase_auth_enabled: bool
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    database_backend: str
    providers: list[ProviderOption]


class ExportRequest(BaseModel):
    resume: ResumeSchema
    format: Literal["pdf", "docx"] = "pdf"
    engine: Literal["auto", "typst", "weasyprint"] = "auto"
    filename_prefix: str | None = Field(default=None, max_length=120)
