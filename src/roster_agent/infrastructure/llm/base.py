"""Provider protocol.  Models return *proposals*, never commands or facts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class LLMRequest:
    system_prompt: str
    user_content: str
    output_schema: dict[str, Any]
    prompt_code: str
    prompt_version: str
    prompt_hash: str
    schema_version: str
    timeout_seconds: float = 20.0


@dataclass(frozen=True, slots=True)
class LLMResponse:
    payload: dict[str, Any]
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int = 0


@runtime_checkable
class LLMProvider(Protocol):
    name: str
    model: str

    def analyze(self, request: LLMRequest) -> LLMResponse:
        """Return a raw JSON payload.  Validation happens outside the provider."""
        ...
