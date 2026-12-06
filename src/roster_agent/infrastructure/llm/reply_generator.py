"""Infrastructure adapter for LLM-generated assistant replies."""

from __future__ import annotations

import time

from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    ReplyAttempt,
    ReplyGenerationError,
    ReplyGenerationResult,
)
from roster_agent.application.services.reply_context import render_reply_user_content
from roster_agent.domain.errors import LLMProviderError
from roster_agent.infrastructure.llm.base import LLMProvider, LLMRequest
from roster_agent.infrastructure.llm.prompt_manager import PromptManager


class LlmAssistantReplyGenerator:
    def __init__(self, *, provider: LLMProvider, prompt_manager: PromptManager) -> None:
        self.provider = provider
        self.prompt_manager = prompt_manager

    def generate(self, request: AssistantReplyGenerationRequest) -> ReplyGenerationResult:
        prompt_code = (
            "redirect_reply" if request.reply_mode in {"REDIRECT", "ASK_QUESTION"} else "assistant_reply"
        )
        prompt = self.prompt_manager.get(prompt_code)
        started = time.perf_counter()
        llm_request = LLMRequest(
            system_prompt=prompt.system_prompt,
            user_content=render_reply_user_content(request),
            output_schema=prompt.output_schema,
            prompt_code=prompt.code,
            prompt_version=prompt.version,
            prompt_hash=prompt.content_hash,
            schema_version=prompt.schema_version,
            timeout_seconds=request.timeout_seconds,
        )
        try:
            response = self.provider.analyze(llm_request)
        except LLMProviderError as exc:
            attempt = ReplyAttempt(
                provider=getattr(self.provider, "name", "unknown"),
                model=getattr(self.provider, "model", "unknown"),
                prompt_version=prompt.version,
                prompt_hash=prompt.content_hash,
                schema_version=prompt.schema_version,
                input_tokens=None,
                output_tokens=None,
                latency_ms=int((time.perf_counter() - started) * 1000),
                status="FAILED",
                error_code=exc.code,
            )
            raise ReplyGenerationError(
                "Reply provider failed",
                attempt=attempt,
                retryable=_is_retryable(exc),
            ) from exc
        return ReplyGenerationResult(
            payload=response.payload,
            provider=response.provider,
            model=response.model,
            prompt_version=prompt.version,
            prompt_hash=prompt.content_hash,
            schema_version=prompt.schema_version,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            latency_ms=response.latency_ms,
        )


def _is_retryable(error: LLMProviderError) -> bool:
    status_code = error.details.get("status_code")
    if status_code is None:
        return True
    try:
        code = int(status_code)
    except (TypeError, ValueError):
        return False
    return code == 429 or code >= 500
