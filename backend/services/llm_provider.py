from __future__ import annotations

import asyncio
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from core.config import LLMProviderName, Settings, get_settings
from core.exceptions import (
    LLMOutputError,
    ProviderAuthError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderUpstreamError,
)
from core.logging import get_logger

logger = get_logger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)

DEFAULT_MODELS: dict[LLMProviderName, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "groq": "openai/gpt-oss-120b",
    "openrouter": "google/gemma-4-31b-it:free",
    "ollama": "llama3.2",
}

SUGGESTED_MODELS: dict[LLMProviderName, list[str]] = {
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-2.5-flash",
    ],
    "groq": [
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-20b",
    ],
    "openrouter": [
        "google/gemma-4-31b-it:free",
        "nvidia/nemotron-3.5-lightning:free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
    ],
    "ollama": [
        "llama3.2",
        "qwen2.5:7b",
        "mistral",
    ],
}


@dataclass(frozen=True)
class LLMRuntimeOverride:
    """Per-request provider override supplied by the UI Settings drawer."""

    provider: LLMProviderName | None = None
    model: str | None = None
    api_key: str | None = None
    ollama_base_url: str | None = None


def _extract_json_candidate(raw_text: str) -> str:
    """Extract the most plausible JSON object or array from an LLM response."""
    text = raw_text.strip()
    if not text:
        return ""

    # Strip markdown code fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    # Locate outermost JSON object or array
    first_obj = text.find("{")
    first_arr = text.find("[")
    candidates = [idx for idx in (first_obj, first_arr) if idx != -1]
    if not candidates:
        return text

    start = min(candidates)
    open_char = text[start]
    close_char = "}" if open_char == "{" else "]"
    end = text.rfind(close_char)
    if end > start:
        return text[start : end + 1]
    return text[start:]


def _remove_trailing_commas(candidate: str) -> str:
    """Clean common trailing comma artifacts before closing braces/brackets."""
    return re.sub(r",\s*([}\]])", r"\1", candidate)


def _dedup_candidates(primary: str, fallbacks: list[str]) -> list[str]:
    out: list[str] = []
    for m in [primary, *fallbacks]:
        clean = m.strip()
        if clean and clean not in out:
            out.append(clean)
    return out


def _is_retryable_model_error(err_lower: str) -> bool:
    return any(
        tok in err_lower
        for tok in (
            "404",
            "not_found",
            "does not exist",
            "no longer available",
            "unavailable for free",
            "no endpoints found",
            "503",
            "unavailable",
            "overloaded",
            "high demand",
            "429",
            "rate limit",
            "resource_exhausted",
        )
    )


def _classify_provider_error(provider: str, exc: Exception) -> Exception:
    msg = str(exc)
    lower = msg.lower()
    if any(tok in lower for tok in ("401", "403", "api key", "invalid_api_key", "unauthorized", "authentication", "permission denied")):
        return ProviderAuthError(
            f"{provider} authentication failed. Check your API key in Settings or .env.",
            details={"provider": provider},
        )
    if any(tok in lower for tok in ("429", "rate limit", "quota", "resource_exhausted", "too many requests")):
        return ProviderRateLimitError(
            f"{provider} rate limit or free-tier quota exceeded. Retry shortly or switch provider in Settings.",
            details={"provider": provider},
        )
    return ProviderUpstreamError(
        f"{provider} request failed: {msg[:300]}",
        details={"provider": provider},
    )


class LLMProvider(ABC):
    """Unified multi-provider LLM interface with strict JSON enforcement and repair."""

    provider_name: LLMProviderName

    def __init__(self, model: str, timeout_seconds: float = 90.0, max_retries: int = 3) -> None:
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(1, max_retries)

    @abstractmethod
    async def _raw_complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        json_mode: bool = True,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        """Execute a raw chat/completion call against the underlying provider."""

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[TModel],
        *,
        temperature: float = 0.15,
    ) -> TModel:
        """
        Generate structured output conforming strictly to `schema_model`.
        Automatically extracts, validates, and repairs malformed JSON across retries.
        """
        schema_json = json.dumps(schema_model.model_json_schema(), indent=2)
        enforced_system = (
            f"{system_prompt.strip()}\n\n"
            "CRITICAL OUTPUT RULES:\n"
            "- Return ONLY valid JSON matching the required JSON Schema below.\n"
            "- Do NOT include markdown prose, explanations, or trailing commas.\n"
            "- Every required field must be present with the exact expected type.\n\n"
            f"JSON_SCHEMA:\n{schema_json}"
        )

        current_prompt = user_prompt
        last_error: str = "Unknown error"
        last_raw: str = ""

        for attempt in range(1, self.max_retries + 1):
            raw_output = await self._raw_complete(
                enforced_system,
                current_prompt,
                temperature=temperature if attempt == 1 else 0.05,
                json_mode=True,
                json_schema=schema_model.model_json_schema(),
            )
            last_raw = raw_output
            candidate = _extract_json_candidate(raw_output)

            for cleaned in (candidate, _remove_trailing_commas(candidate)):
                if not cleaned:
                    continue
                try:
                    data = json.loads(cleaned)
                    return schema_model.model_validate(data)
                except (json.JSONDecodeError, ValidationError) as err:
                    last_error = str(err)

            logger.warning(
                "LLM returned invalid JSON; scheduling repair retry",
                extra={
                    "extra_data": {
                        "provider": self.provider_name,
                        "model": self.model,
                        "attempt": attempt,
                        "error": last_error[:300],
                    }
                },
            )

            if attempt < self.max_retries:
                await asyncio.sleep(min(2.0 * attempt, 5.0))
                current_prompt = (
                    "Your previous response failed strict JSON schema validation.\n"
                    f"VALIDATION_OR_PARSE_ERROR:\n{last_error}\n\n"
                    f"PREVIOUS_OUTPUT:\n{last_raw[:4000]}\n\n"
                    "Repair the JSON so it strictly satisfies the JSON_SCHEMA. "
                    "Return ONLY the repaired JSON object with no extra text."
                )

        raise LLMOutputError(
            f"{self.provider_name} ({self.model}) failed to produce valid JSON after {self.max_retries} attempts: {last_error[:300]}",
            details={"provider": self.provider_name, "model": self.model},
        )


class GeminiLLMProvider(LLMProvider):
    provider_name: LLMProviderName = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float = 90.0,
        max_retries: int = 3,
    ) -> None:
        if not api_key.strip():
            raise ProviderConfigurationError(
                "Google Gemini API key is missing. Set GEMINI_API_KEY in .env or enter it in Settings."
            )
        super().__init__(model=model, timeout_seconds=timeout_seconds, max_retries=max_retries)
        self.api_key = api_key.strip()

    async def _raw_complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        json_mode: bool = True,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        from google import genai
        from google.genai import types

        def _invoke() -> str:
            client = genai.Client(api_key=self.api_key)
            config_kwargs: dict[str, Any] = {
                "system_instruction": system_prompt,
                "temperature": temperature,
            }
            if json_mode:
                config_kwargs["response_mime_type"] = "application/json"

            candidates = _dedup_candidates(
                self.model,
                ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"],
            )

            last_err: Exception | None = None
            for idx, candidate in enumerate(candidates):
                try:
                    response = client.models.generate_content(
                        model=candidate,
                        contents=user_prompt,
                        config=types.GenerateContentConfig(**config_kwargs),
                    )
                    if idx > 0:
                        logger.warning(
                            "Gemini model fallback succeeded",
                            extra={"extra_data": {"requested": self.model, "fallback": candidate}},
                        )
                        self.model = candidate
                    return response.text or ""
                except Exception as err:
                    last_err = err
                    if idx < len(candidates) - 1 and _is_retryable_model_error(str(err).lower()):
                        continue
                    raise
            if last_err:
                raise last_err
            return ""

        try:
            return await asyncio.wait_for(asyncio.to_thread(_invoke), timeout=self.timeout_seconds)
        except asyncio.TimeoutError as exc:
            raise ProviderUpstreamError("Gemini API request timed out.") from exc
        except Exception as exc:
            raise _classify_provider_error("Gemini", exc) from exc


class GroqLLMProvider(LLMProvider):
    provider_name: LLMProviderName = "groq"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float = 90.0,
        max_retries: int = 3,
    ) -> None:
        if not api_key.strip():
            raise ProviderConfigurationError(
                "Groq API key is missing. Set GROQ_API_KEY in .env or enter it in Settings."
            )
        super().__init__(model=model, timeout_seconds=timeout_seconds, max_retries=max_retries)
        self.api_key = api_key.strip()

    async def _raw_complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        json_mode: bool = True,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        from groq import AsyncGroq

        client = AsyncGroq(api_key=self.api_key, timeout=self.timeout_seconds)
        candidates = _dedup_candidates(
            self.model,
            ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"],
        )

        last_exc: Exception | None = None
        for idx, candidate in enumerate(candidates):
            kwargs: dict[str, Any] = {
                "model": candidate,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            try:
                completion = await client.chat.completions.create(**kwargs)
                if idx > 0:
                    logger.warning(
                        "Groq model fallback succeeded",
                        extra={"extra_data": {"requested": self.model, "fallback": candidate}},
                    )
                    self.model = candidate
                return completion.choices[0].message.content or ""
            except Exception as exc:
                last_exc = exc
                if idx < len(candidates) - 1 and _is_retryable_model_error(str(exc).lower()):
                    await asyncio.sleep(0.5)
                    continue
                raise _classify_provider_error("Groq", exc) from exc
        if last_exc:
            raise _classify_provider_error("Groq", last_exc) from last_exc
        return ""


class OpenRouterLLMProvider(LLMProvider):
    provider_name: LLMProviderName = "openrouter"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout_seconds: float = 90.0,
        max_retries: int = 3,
    ) -> None:
        if not api_key.strip():
            raise ProviderConfigurationError(
                "OpenRouter API key is missing. Set OPENROUTER_API_KEY in .env or enter it in Settings."
            )
        super().__init__(model=model, timeout_seconds=timeout_seconds, max_retries=max_retries)
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")

    async def _raw_complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        json_mode: bool = True,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
            default_headers={
                "HTTP-Referer": "https://tailorcv.app",
                "X-Title": "TailorCV AI Resume Tailoring Studio",
            },
        )
        candidates = _dedup_candidates(
            self.model,
            [
                "google/gemma-4-31b-it:free",
                "nvidia/nemotron-3.5-lightning:free",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
            ],
        )

        last_exc: Exception | None = None
        for idx, candidate in enumerate(candidates):
            kwargs: dict[str, Any] = {
                "model": candidate,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            try:
                completion = await client.chat.completions.create(**kwargs)
                if idx > 0:
                    logger.warning(
                        "OpenRouter model fallback succeeded",
                        extra={"extra_data": {"requested": self.model, "fallback": candidate}},
                    )
                    self.model = candidate
                return completion.choices[0].message.content or ""
            except Exception as exc:
                last_exc = exc
                err_lower = str(exc).lower()
                if json_mode and "response_format" in err_lower:
                    kwargs.pop("response_format", None)
                    try:
                        completion = await client.chat.completions.create(**kwargs)
                        return completion.choices[0].message.content or ""
                    except Exception as retry_exc:
                        exc = retry_exc
                        last_exc = retry_exc
                        err_lower = str(retry_exc).lower()
                if idx < len(candidates) - 1 and _is_retryable_model_error(err_lower):
                    await asyncio.sleep(0.5)
                    continue
                raise _classify_provider_error("OpenRouter", exc) from exc
        if last_exc:
            raise _classify_provider_error("OpenRouter", last_exc) from last_exc
        return ""


class OllamaLLMProvider(LLMProvider):
    provider_name: LLMProviderName = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float = 120.0,
        max_retries: int = 3,
    ) -> None:
        super().__init__(model=model, timeout_seconds=timeout_seconds, max_retries=max_retries)
        self.base_url = base_url.rstrip("/")

    async def _raw_complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.2,
        json_mode: bool = True,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"

        urls_to_try = [self.base_url]
        if "://localhost:" in self.base_url:
            urls_to_try.append(self.base_url.replace("://localhost:", "://127.0.0.1:"))

        last_exc: Exception | None = None
        for url in urls_to_try:
            try:
                async with httpx.AsyncClient(timeout=self.timeout_seconds, trust_env=False) as client:
                    response = await client.post(f"{url}/api/chat", json=payload)
                    if response.status_code == 404:
                        raise ProviderUpstreamError(
                            f"Ollama model '{self.model}' not found at {url}. Run `ollama pull {self.model}` first."
                        )
                    response.raise_for_status()
                    body = response.json()
                    return str(body.get("message", {}).get("content", ""))
            except httpx.ConnectError as exc:
                last_exc = exc
                continue
            except ProviderUpstreamError:
                raise
            except Exception as exc:
                raise _classify_provider_error("Ollama", exc) from exc

        raise ProviderUpstreamError(
            f"Cannot reach Ollama at {self.base_url}. Ensure Ollama is installed and running locally (`ollama serve`), or switch to Gemini, Groq, or OpenRouter in Settings."
        ) from last_exc


def create_llm_provider(
    override: LLMRuntimeOverride | None = None,
    settings: Settings | None = None,
) -> LLMProvider:
    """Factory returning the configured or overridden LLMProvider implementation."""
    cfg = settings or get_settings()
    override = override or LLMRuntimeOverride()

    provider: LLMProviderName = override.provider or cfg.llm_provider

    if provider == "gemini":
        api_key = (override.api_key or "").strip() or cfg.gemini_api_key
        model = (override.model or "").strip() or cfg.gemini_model or DEFAULT_MODELS["gemini"]
        return GeminiLLMProvider(
            api_key=api_key,
            model=model,
            timeout_seconds=cfg.llm_timeout_seconds,
            max_retries=cfg.llm_max_retries,
        )

    if provider == "groq":
        api_key = (override.api_key or "").strip() or cfg.groq_api_key
        model = (override.model or "").strip() or cfg.groq_model or DEFAULT_MODELS["groq"]
        return GroqLLMProvider(
            api_key=api_key,
            model=model,
            timeout_seconds=cfg.llm_timeout_seconds,
            max_retries=cfg.llm_max_retries,
        )

    if provider == "openrouter":
        api_key = (override.api_key or "").strip() or cfg.openrouter_api_key
        model = (override.model or "").strip() or cfg.openrouter_model or DEFAULT_MODELS["openrouter"]
        return OpenRouterLLMProvider(
            api_key=api_key,
            model=model,
            base_url=cfg.openrouter_base_url,
            timeout_seconds=cfg.llm_timeout_seconds,
            max_retries=cfg.llm_max_retries,
        )

    if provider == "ollama":
        base_url = (override.ollama_base_url or "").strip() or cfg.ollama_base_url
        model = (override.model or "").strip() or cfg.ollama_model or DEFAULT_MODELS["ollama"]
        return OllamaLLMProvider(
            base_url=base_url,
            model=model,
            timeout_seconds=max(cfg.llm_timeout_seconds, 120.0),
            max_retries=cfg.llm_max_retries,
        )

    raise ProviderConfigurationError(f"Unsupported LLM provider: {provider}")
