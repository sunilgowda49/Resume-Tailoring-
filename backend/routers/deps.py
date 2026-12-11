from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header

from core.config import EmbeddingProviderName, LLMProviderName, Settings, get_settings
from services.llm_provider import LLMProvider, LLMRuntimeOverride, create_llm_provider


def get_llm_override(
    x_llm_provider: Annotated[str | None, Header()] = None,
    x_llm_model: Annotated[str | None, Header()] = None,
    x_llm_api_key: Annotated[str | None, Header()] = None,
    x_ollama_base_url: Annotated[str | None, Header()] = None,
) -> LLMRuntimeOverride:
    provider: LLMProviderName | None = None
    if x_llm_provider:
        candidate = x_llm_provider.strip().lower()
        if candidate in ("gemini", "groq", "openrouter", "ollama"):
            provider = candidate  # type: ignore[assignment]

    return LLMRuntimeOverride(
        provider=provider,
        model=x_llm_model.strip() if x_llm_model and x_llm_model.strip() else None,
        api_key=x_llm_api_key.strip() if x_llm_api_key and x_llm_api_key.strip() else None,
        ollama_base_url=x_ollama_base_url.strip() if x_ollama_base_url and x_ollama_base_url.strip() else None,
    )


def get_active_llm_provider(
    override: LLMRuntimeOverride = Depends(get_llm_override),
    settings: Settings = Depends(get_settings),
) -> LLMProvider:
    return create_llm_provider(override=override, settings=settings)


def get_embedding_override(
    x_embedding_provider: Annotated[str | None, Header()] = None,
) -> EmbeddingProviderName | None:
    if x_embedding_provider:
        val = x_embedding_provider.strip().lower()
        if val in ("local", "gemini"):
            return val  # type: ignore[return-value]
    return None


def get_gemini_key_override(
    x_llm_provider: Annotated[str | None, Header()] = None,
    x_llm_api_key: Annotated[str | None, Header()] = None,
    x_gemini_api_key: Annotated[str | None, Header()] = None,
) -> str | None:
    if x_gemini_api_key and x_gemini_api_key.strip():
        return x_gemini_api_key.strip()
    if (x_llm_provider or "").strip().lower() == "gemini" and x_llm_api_key and x_llm_api_key.strip():
        return x_llm_api_key.strip()
    return None
