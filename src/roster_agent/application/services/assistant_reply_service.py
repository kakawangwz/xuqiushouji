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
from roster_agent.application.services.reply_policy import ReplyMode, ReplyPolicy


class AssistantReplyService:
    def __init__(
        self,
        *,
        generator: AssistantReplyGenerator,
        scanner: ReplyTextScanner,
        validator: AssistantReplyValidator | None = None,
        policy: ReplyPolicy | None = None,
        enabled: bool = True,
        timeout_seconds: float = 10.0,
        max_attempts: int = 2,
    ) -> None:
        self.generator = generator
        self.scanner = scanner
        self.validator = validator or AssistantReplyValidator()
        self.policy = policy or ReplyPolicy()
        self.enabled = enabled
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max(1, max_attempts)

    def compose(self, request: AssistantReplyRequest) -> AssistantReplyOutcome:
        mode = self.policy.resolve(request.generation.session_status, request.intents)
        if mode is ReplyMode.NONE:
            # Silent listening: no assistant message at all, not even a fixed
            # safety/product-help fallback.  The analysis is still recorded.
            return AssistantReplyOutcome(
                text=None,
                content_status="SAFE",
                source="NONE",
                attempts=(),
                fallback_used=False,
            )
        mark_question = mode is ReplyMode.SUBSTANTIVE_LLM
        prompt_code = (
            "redirect_reply"
            if mode in {ReplyMode.REDIRECT_LLM, ReplyMode.ASK_QUESTION_LLM}
            else "assistant_reply"
        )
        generation = replace(
            request.generation,
            timeout_seconds=self.timeout_seconds,
            reply_mode=(
                "ASK_QUESTION"
                if mode is ReplyMode.ASK_QUESTION_LLM
                else "REDIRECT"
                if mode is ReplyMode.REDIRECT_LLM
                else "SUBSTANTIVE"
            ),
        )
        if not self.enabled:
            return self._fallback(
                request,
                (),
                source="FALLBACK",
                fallback_used=True,
                validation_error="REPLY_DISABLED",
                mark_question=mark_question,
                prompt_code=prompt_code,
            )
        if mode is ReplyMode.SAFETY_FIXED:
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
                    mark_question=mark_question,
                    prompt_code=prompt_code,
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
                    mark_question=mark_question,
                    prompt_code=prompt_code,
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
                # Validate against the mode-adjusted generation so redirect/
                # explain replies are not held to the planned-question contract.
                text = self.validator.validate(result.payload, replace(request, generation=generation))
            except ReplyValidationError as exc:
                return self._fallback(
                    request,
                    tuple(attempts),
                    source="FALLBACK",
                    fallback_used=True,
                    validation_error=exc.code,
                    mark_question=mark_question,
                    prompt_code=prompt_code,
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
                    mark_question=mark_question,
                    prompt_code=prompt_code,
                )
            asked_question_id: str | None = None
            if mark_question:
                asked_question_id = request.generation.question_id
            else:
                used_question_id = result.payload.get("used_question_id")
                if used_question_id is not None and used_question_id == request.generation.question_id:
                    asked_question_id = used_question_id
            return AssistantReplyOutcome(
                text=scan.text,
                content_status=scan.status,
                source="LLM",
                prompt_code=prompt_code,
                asked_question_id=asked_question_id,
                attempts=tuple(attempts),
            )

        return self._fallback(
            request,
            tuple(attempts),
            source="FALLBACK",
            fallback_used=True,
            validation_error="REPLY_GENERATION_FAILED",
            mark_question=mark_question,
            prompt_code=prompt_code,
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
        mark_question: bool = True,
        prompt_code: str = "assistant_reply",
    ) -> AssistantReplyOutcome:
        fallback = request.fallback_reply
        if not fallback:
            return AssistantReplyOutcome(
                text=None,
                content_status="SAFE",
                source="NONE",
                prompt_code=prompt_code,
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
                prompt_code=prompt_code,
                attempts=attempts,
                fallback_used=fallback_used,
                validation_error=validation_error,
                dlp_blocked=True,
            )
        return AssistantReplyOutcome(
            text=scan.text,
            content_status=scan.status,
            source=source,
            prompt_code=prompt_code,
            asked_question_id=(
                request.generation.question_id if source == "FALLBACK" and mark_question else None
            ),
            attempts=attempts,
            fallback_used=fallback_used,
            validation_error=validation_error,
            dlp_blocked=dlp_blocked,
        )
