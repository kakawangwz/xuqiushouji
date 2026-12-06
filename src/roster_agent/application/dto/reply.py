"""Application-level reply-generation DTOs and ports' data contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ReplyField:
    field_code: str
    label_zh: str | None = None
    display_value: str | None = None
    raw_text: str | None = None
    #: Exact string the validator accepts in referenced_values.
    exact_value: str | None = None


@dataclass(frozen=True, slots=True)
class ReplyLedgerItem:
    display_no: str
    title: str
    status: str


@dataclass(frozen=True, slots=True)
class AssistantReplyGenerationRequest:
    message_text: str
    session_status: str
    scenario_type: str
    primary_intent: str
    secondary_intents: tuple[str, ...] = field(default_factory=tuple)
    operation_types: tuple[str, ...] = field(default_factory=tuple)
    fields: tuple[ReplyField, ...] = field(default_factory=tuple)
    missing_fields: tuple[ReplyField, ...] = field(default_factory=tuple)
    ambiguities: tuple[str, ...] = field(default_factory=tuple)
    risk_flags: tuple[str, ...] = field(default_factory=tuple)
    confirmed_requirements: tuple[ReplyLedgerItem, ...] = field(default_factory=tuple)
    open_requirements: tuple[ReplyLedgerItem, ...] = field(default_factory=tuple)
    question_id: str | None = None
    question_text: str | None = None
    question_kind: str = "PLANNED"
    discrepancy: tuple[str, str, str] | None = None
    performed_actions: tuple[str, ...] = field(default_factory=tuple)
    #: SUBSTANTIVE | REDIRECT | ASK_QUESTION; selects the prompt code.
    reply_mode: str = "SUBSTANTIVE"
    consecutive_off_topic: int = 0
    topic_anchor: str | None = None
    allowed_values: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    allowed_requirement_display_nos: tuple[str, ...] = field(default_factory=tuple)
    captured_count: int = 0
    timeout_seconds: float = 10.0


@dataclass(frozen=True, slots=True)
class ReplyGenerationResult:
    payload: dict[str, Any]
    provider: str
    model: str
    prompt_version: str
    prompt_hash: str
    schema_version: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int = 0


@dataclass(frozen=True, slots=True)
class ReplyAttempt:
    provider: str
    model: str
    prompt_version: str
    prompt_hash: str
    schema_version: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    status: str
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class ReplyScanResult:
    text: str
    status: str  # SAFE | REDACTED | BLOCKED


@dataclass(frozen=True, slots=True)
class AssistantReplyRequest:
    generation: AssistantReplyGenerationRequest
    intents: frozenset[str]
    fallback_reply: str | None = None
    allowed_values: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    allowed_requirement_display_nos: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class AssistantReplyOutcome:
    text: str | None
    content_status: str
    source: str  # LLM | FALLBACK | SAFETY | PRODUCT_HELP | NONE
    prompt_code: str = "assistant_reply"
    asked_question_id: str | None = None
    attempts: tuple[ReplyAttempt, ...] = field(default_factory=tuple)
    fallback_used: bool = False
    validation_error: str | None = None
    dlp_blocked: bool = False


class ReplyGenerationError(Exception):
    """A provider attempt failed; carries operational metadata for llm_calls."""

    def __init__(self, message: str, *, attempt: ReplyAttempt, retryable: bool) -> None:
        super().__init__(message)
        self.attempt = attempt
        self.retryable = retryable


class ReplyValidationError(Exception):
    def __init__(self, message: str, *, code: str = "REPLY_VALIDATION_FAILED") -> None:
        super().__init__(message)
        self.code = code
