from __future__ import annotations

from fastapi import APIRouter, Depends

from core.config import Settings, get_settings
from schemas.settings import ProviderOption, RuntimeSettingsOut
from services.exporter import is_typst_cli_available, is_weasyprint_available
from services.llm_provider import DEFAULT_MODELS, SUGGESTED_MODELS

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/providers", response_model=RuntimeSettingsOut)
def get_runtime_settings(settings: Settings = Depends(get_settings)) -> RuntimeSettingsOut:
    providers = [
        ProviderOption(
            id="gemini",
            label="Google Gemini (Free Tier)",
            default_model=settings.gemini_model or DEFAULT_MODELS["gemini"],
            suggested_models=SUGGESTED_MODELS["gemini"],
            configured_in_env=bool(settings.gemini_api_key.strip()),
            requires_api_key=True,
        ),
        ProviderOption(
            id="groq",
            label="Groq (Ultra-Fast Free Tier)",
            default_model=settings.groq_model or DEFAULT_MODELS["groq"],
            suggested_models=SUGGESTED_MODELS["groq"],
            configured_in_env=bool(settings.groq_api_key.strip()),
            requires_api_key=True,
        ),
        ProviderOption(
            id="openrouter",
            label="OpenRouter (Free Models)",
            default_model=settings.openrouter_model or DEFAULT_MODELS["openrouter"],
            suggested_models=SUGGESTED_MODELS["openrouter"],
            configured_in_env=bool(settings.openrouter_api_key.strip()),
            requires_api_key=True,
            base_url=settings.openrouter_base_url,
        ),
        ProviderOption(
            id="ollama",
            label="Ollama (100% Local)",
            default_model=settings.ollama_model or DEFAULT_MODELS["ollama"],
            suggested_models=SUGGESTED_MODELS["ollama"],
            configured_in_env=True,
            requires_api_key=False,
            base_url=settings.ollama_base_url,
        ),
    ]
    return RuntimeSettingsOut(
        default_provider=settings.llm_provider,
        default_embedding_provider=settings.embedding_provider,
        default_pdf_engine=settings.pdf_engine,
        typst_available=is_typst_cli_available(),
        weasyprint_available=is_weasyprint_available(),
        supabase_auth_enabled=settings.supabase_auth_enabled,
        supabase_url=settings.supabase_url.strip() or None,
        supabase_anon_key=settings.resolved_supabase_public_key or None,
        database_backend="sqlite" if settings.is_sqlite else "postgresql",
        providers=providers,
    )
