"""Uniform API error envelope.

Errors never echo message bodies, tokens, prompts or credentials (FR-038).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from roster_agent.domain.errors import DomainError

ERROR_HTTP_STATUS: dict[str, int] = {
    "INVALID_ARGUMENT": 400,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "RESOURCE_NOT_FOUND": 404,
    "VERSION_CONFLICT": 409,
    "SESSION_CLOSED": 409,
    "SESSION_PAUSED": 409,
    "MESSAGE_SEQUENCE_BLOCKED": 409,
    "MESSAGE_TOO_LARGE": 413,
    "DOMAIN_VALIDATION_FAILED": 422,
    "SENSITIVE_CONTENT_REQUIRES_REDACTION": 422,
    "RATE_LIMITED": 429,
    "LLM_PROVIDER_ERROR": 502,
    "PROCESSING_UNAVAILABLE": 503,
    "PROCESSING_TIMEOUT": 504,
}


class ApiError(BaseModel):
    """RFC-ish error body, stable across all endpoints."""

    code: str = Field(description="Machine-readable error code")
    message: str = Field(description="Human readable, safe to show to the user")
    request_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


def from_domain_error(error: DomainError, request_id: str | None = None) -> tuple[int, ApiError]:
    code = error.code
    if code == "DOMAIN_VALIDATION_FAILED" and error.details.get("code"):
        code = str(error.details["code"])
    status = ERROR_HTTP_STATUS.get(code, 422)
    return status, ApiError(
        code=code,
        message=error.message,
        request_id=request_id,
        details=_safe_details(error.details),
    )


_SENSITIVE_KEYS = {"content", "content_redacted", "raw_text", "prompt", "token", "authorization"}


def _safe_details(details: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in details.items() if k.lower() not in _SENSITIVE_KEYS}
