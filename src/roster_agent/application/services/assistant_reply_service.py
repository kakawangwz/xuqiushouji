"""LLM reply composition with retry, validation, DLP and template fallback."""

from __future__ import annotations

from dataclasses import replace

from roster_agent.application.dto.reply import (
    AssistantReplyOutcome,
    AssistantReplyRequest,
    ReplyAttempt,
    ReplyGenerationError,
    ReplyValidationError,
)
from roster_agent.application.ports import AssistantReplyGenerator, ReplyTextScanner
from roster_agent.application.services.assistant_reply_validator import AssistantReplyValidator
from roster_agent.domain.enums import SessionStatus
from roster_agent.domain.session.policies import allows_auto_follow_up

_SAFETY_INTENTS = frozenset({"OFF_TOPIC", "OUT_OF_SCOPE", "SENSITIVE_PRIVACY"})


class AssistantReplyService:
    def __init__(
        self,
        *,
        generator: AssistantReplyGenerator,
        scanner: ReplyTextScanner,
        validator: AssistantReplyValidator | None = None,
        enabled: bool = True,
        timeout_seconds: float = 10.0,
        max_attempts: int = 2,
    ) -> None:
        self.generator = generator
        self.scanner = scanner
        self.validator = validator or AssistantReplyValidator()
        self.enabled = enabled
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max(1, max_attempts)

    def compose(self, request: AssistantReplyRequest) -> AssistantReplyOutcome:
        generation = replace(
            request.generation,
            timeout_seconds=self.timeout_seconds,
            allowed_values=request.allowed_values,
            allowed_requirement_display_nos=request.allowed_requirement_display_nos,
        )
        if not self.enabled:
            return self._fallback(
                request,
                (),
                source="FALLBACK",
                fallback_used=True,
                validation_error="REPLY_DISABLED",
            )
        if not allows_auto_follow_up(SessionStatus(generation.session_status)):
            return self._fallback(request, (), source="NONE", fallback_used=False)
        if "PRODUCT_HELP" in request.intents:
            return self._fallback(request, (), source="PRODUCT_HELP", fallback_used=False)
        if request.intents & _SAFETY_INTENTS:
            return self._fallback(request, (), source="SAFETY", fallback_used=False)

        attempts: list[ReplyAttempt] = []
        for attempt_index in range(self.max_attempts):
            try:
                result = self.generator.generate(generation)
            except ReplyGenerationError as exc:
                attempts.append(exc.attempt)
                if exc.retryable and attempt_index + 1 < self.max_attempts:
                    continue
                return self._fallback(
                    request,
                    tuple(attempts),
                    source="FALLBACK",
                    fallback_used=True,
                    validation_error=exc.attempt.error_code or "REPLY_GENERATION_FAILED",
                )
            except Exception:
                attempts.append(
                    ReplyAttempt(
                        provider="unknown",
                        model="unknown",
                        prompt_version="unknown",
                        prompt_hash="unknown",
                        schema_version="unknown",
                        input_tokens=None,
                        output_tokens=None,
                        latency_ms=0,
                        status="FAILED",
                        error_code="REPLY_GENERATION_FAILED",
                    )
                )
                return self._fallback(
                    request,
                    tuple(attempts),
                    source="FALLBACK",
                    fallback_used=True,
                    validation_error="REPLY_GENERATION_FAILED",
                )

            attempts.append(
                ReplyAttempt(
                    provider=result.provider,
                    model=result.model,
                    prompt_version=result.prompt_version,
                    prompt_hash=result.prompt_hash,
                    schema_version=result.schema_version,
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                    latency_ms=result.latency_ms,
                    status="SUCCESS",
                )
            )
            try:
                text = self.validator.validate(result.payload, request)
            except ReplyValidationError as exc:
                return self._fallback(
                    request,
                    tuple(attempts),
                    source="FALLBACK",
                    fallback_used=True,
                    validation_error=exc.code,
                )

            scan = self.scanner.scan(text)
            if scan.status == "BLOCKED":
                return self._fallback(
                    request,
                    tuple(attempts),
                    source="FALLBACK",
                    fallback_used=True,
                    validation_error="REPLY_DLP_BLOCKED",
                    dlp_blocked=True,
                )
            return AssistantReplyOutcome(
                text=scan.text,
                content_status=scan.status,
                source="LLM",
                asked_question_id=request.generation.question_id,
                attempts=tuple(attempts),
            )

        return self._fallback(
            request,
            tuple(attempts),
            source="FALLBACK",
            fallback_used=True,
            validation_error="REPLY_GENERATION_FAILED",
        )

    def _fallback(
        self,
        request: AssistantReplyRequest,
        attempts: tuple[ReplyAttempt, ...],
        *,
        source: str,
        fallback_used: bool,
        validation_error: str | None = None,
        dlp_blocked: bool = False,
    ) -> AssistantReplyOutcome:
        fallback = request.fallback_reply
        if not fallback:
            return AssistantReplyOutcome(
                text=None,
                content_status="SAFE",
                source="NONE",
                attempts=attempts,
                fallback_used=fallback_used,
                validation_error=validation_error,
                dlp_blocked=dlp_blocked,
            )
        scan = self.scanner.scan(fallback)
        if scan.status == "BLOCKED":
            return AssistantReplyOutcome(
                text=None,
                content_status="SAFE",
                source="NONE",
                attempts=attempts,
                fallback_used=fallback_used,
                validation_error=validation_error,
                dlp_blocked=True,
            )
        return AssistantReplyOutcome(
            text=scan.text,
            content_status=scan.status,
            source=source,
            asked_question_id=request.generation.question_id if source == "FALLBACK" else None,
            attempts=attempts,
            fallback_used=fallback_used,
            validation_error=validation_error,
            dlp_blocked=dlp_blocked,
        )
