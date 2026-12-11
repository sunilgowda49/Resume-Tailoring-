from __future__ import annotations

from typing import Any


class TailorCVError(Exception):
    """Base domain exception mapped to clean HTTP error payloads."""

    def __init__(
        self,
        message: str,
        status_code: int = 500,
        code: str = "internal_error",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


class ProviderConfigurationError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=400,
            code="provider_not_configured",
            details=details,
        )


class ProviderAuthError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=401,
            code="provider_auth_error",
            details=details,
        )


class ProviderRateLimitError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=429,
            code="provider_rate_limited",
            details=details,
        )


class ProviderUpstreamError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=502,
            code="provider_upstream_error",
            details=details,
        )


class LLMOutputError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=502,
            code="llm_invalid_json",
            details=details,
        )


class ResumeParseError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=422,
            code="resume_parse_error",
            details=details,
        )


class ResourceNotFoundError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=404,
            code="not_found",
            details=details,
        )


class UnauthorizedError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=401,
            code="unauthorized",
            details=details,
        )


class ExportError(TailorCVError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=500,
            code="export_error",
            details=details,
        )
