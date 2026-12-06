from dataclasses import replace

import pytest

from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    ReplyGenerationError,
)
from roster_agent.domain.errors import LLMProviderError
from roster_agent.infrastructure.llm.base import LLMResponse
from roster_agent.infrastructure.llm.prompt_manager import PromptManager
from roster_agent.infrastructure.llm.reply_generator import LlmAssistantReplyGenerator


class FakeProvider:
    name = "fake"
    model = "fake-model"

    def __init__(self, *, error: LLMProviderError | None = None) -> None:
        self.error = error
        self.requests = []

    def analyze(self, request):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return LLMResponse(
            payload={
                "schema_version": "1.0",
                "reply_text": "已记录。",
                "used_question_id": None,
                "referenced_values": [],
            },
            provider=self.name,
            model=self.model,
            input_tokens=11,
            output_tokens=22,
            latency_ms=7,
        )


def _request() -> AssistantReplyGenerationRequest:
    return AssistantReplyGenerationRequest(
        message_text="普通病区夜班至少 3 个护士。",
        session_status="COLLECTING",
        scenario_type="NEW_SYSTEM",
        primary_intent="ADD_REQUIREMENT",
        question_id="q-1",
        question_text="您希望按病区确认吗？",
        timeout_seconds=10.0,
    )


def test_generator_uses_reply_prompt_and_returns_metadata() -> None:
    provider = FakeProvider()
    generator = LlmAssistantReplyGenerator(provider=provider, prompt_manager=PromptManager())

    result = generator.generate(_request())

    assert result.provider == "fake"
    assert result.prompt_version == "v1.5.0"
    assert result.prompt_hash
    assert result.input_tokens == 11
    assert provider.requests
    assert "<<<MESSAGE_START>>>" in provider.requests[0].user_content
    assert provider.requests[0].timeout_seconds == 10.0


def test_generator_uses_redirect_prompt_for_redirect_mode() -> None:
    provider = FakeProvider()
    generator = LlmAssistantReplyGenerator(provider=provider, prompt_manager=PromptManager())

    result = generator.generate(replace(_request(), reply_mode="REDIRECT"))

    assert result.prompt_version == "v1.1.0"
    assert "回复模式：REDIRECT" in provider.requests[0].user_content


def test_generator_wraps_retryable_provider_error() -> None:
    provider = FakeProvider(error=LLMProviderError("rate limited", details={"status_code": 429}))
    generator = LlmAssistantReplyGenerator(provider=provider, prompt_manager=PromptManager())

    with pytest.raises(ReplyGenerationError) as exc:
        generator.generate(_request())
    assert exc.value.retryable is True
    assert exc.value.attempt.status == "FAILED"
    assert exc.value.attempt.prompt_version == "v1.5.0"


def test_generator_does_not_retry_auth_errors() -> None:
    provider = FakeProvider(error=LLMProviderError("unauthorized", details={"status_code": 401}))
    generator = LlmAssistantReplyGenerator(provider=provider, prompt_manager=PromptManager())

    with pytest.raises(ReplyGenerationError) as exc:
        generator.generate(_request())
    assert exc.value.retryable is False


def test_generator_treats_timeout_without_status_as_retryable() -> None:
    provider = FakeProvider(error=LLMProviderError("timeout"))
    generator = LlmAssistantReplyGenerator(provider=provider, prompt_manager=PromptManager())

    with pytest.raises(ReplyGenerationError) as exc:
        generator.generate(_request())
    assert exc.value.retryable is True
