from __future__ import annotations

import asyncio
from typing import Any

import pytest
from pydantic import BaseModel

from core.config import Settings
from core.exceptions import LLMOutputError, ProviderConfigurationError
from services.llm_provider import LLMProvider, LLMRuntimeOverride, create_llm_provider


class _SampleSchema(BaseModel):
    role: str
    skills: list[str]


class _ScriptedLLMProvider(LLMProvider):
    provider_name = "gemini"

    def __init__(self, responses: list[str], max_retries: int = 3) -> None:
        super().__init__(model="test-model", max_retries=max_retries)
        self._responses = list(responses)
        self.calls = 0

    async def _raw_complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        json_mode: bool = True,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def test_llm_provider_strips_fences_and_trailing_commas() -> None:
    provider = _ScriptedLLMProvider(
        ['```json\n{"role": "Backend Engineer", "skills": ["Python", "FastAPI",],}\n```']
    )
    parsed = asyncio.run(provider.generate_json("sys", "usr", _SampleSchema))
    assert parsed.role == "Backend Engineer"
    assert parsed.skills == ["Python", "FastAPI"]
    assert provider.calls == 1


def test_llm_provider_auto_repairs_invalid_json_on_retry() -> None:
    provider = _ScriptedLLMProvider(
        [
            '{"role": 123, "skills": "not-a-list"}',
            '{"role": "Staff Engineer", "skills": ["Go", "Kubernetes"]}',
        ],
        max_retries=2,
    )
    parsed = asyncio.run(provider.generate_json("sys", "usr", _SampleSchema))
    assert parsed.role == "Staff Engineer"
    assert parsed.skills == ["Go", "Kubernetes"]
    assert provider.calls == 2


def test_llm_provider_raises_after_exhausting_repair_retries() -> None:
    provider = _ScriptedLLMProvider(["not json at all", "{still broken"], max_retries=2)
    with pytest.raises(LLMOutputError):
        asyncio.run(provider.generate_json("sys", "usr", _SampleSchema))
    assert provider.calls == 2


def test_factory_validates_missing_api_keys_and_supports_ollama_without_key() -> None:
    empty_settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="",
        groq_api_key="",
        openrouter_api_key="",
    )
    with pytest.raises(ProviderConfigurationError):
        create_llm_provider(settings=empty_settings)

    ollama = create_llm_provider(
        override=LLMRuntimeOverride(provider="ollama", model="llama3.2"),
        settings=empty_settings,
    )
    assert ollama.provider_name == "ollama"
    assert ollama.model == "llama3.2"
