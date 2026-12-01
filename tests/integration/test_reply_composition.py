"""Integration: LLM reply composition through the real worker pipeline."""

from __future__ import annotations

import re
import uuid

import pytest
from sqlalchemy import text
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.application.dto.api_models import SessionControlRequest
from roster_agent.domain.enums import SessionControlCommand
from roster_agent.domain.errors import DomainError, LLMProviderError
from roster_agent.infrastructure.db.session_factory import session_scope
from roster_agent.infrastructure.llm.base import LLMRequest, LLMResponse
from roster_agent.infrastructure.llm.providers.mock import MockProvider

pytestmark = pytest.mark.integration

MESSAGE = "普通病区夜班至少 3 个护士。"


class ReplyProvider(MockProvider):
    """Mock analysis, plus a deterministic assistant-reply branch."""

    def __init__(self, mode: str = "success", canned: dict | None = None) -> None:
        super().__init__(canned)
        self.mode = mode
        self.reply_calls = 0

    def analyze(self, request: LLMRequest) -> LLMResponse:
        if request.prompt_code != "assistant_reply":
            return super().analyze(request)
        self.reply_calls += 1
        if self.mode == "fail_always" or (self.mode == "fail_once" and self.reply_calls == 1):
            raise LLMProviderError("timeout")
        match = re.search(r"本轮计划主问题 id：([^\n]+)", request.user_content)
        used_question_id = match.group(1).strip() if match else None
        reply_text = (
            "已记录夜班至少 3 个护士。您希望按病区确认吗？"
            if used_question_id
            else "已记录当前需求，可以继续补充或生成阶段报告。"
        )
        return LLMResponse(
            payload={
                "schema_version": "1.0",
                "reply_text": reply_text,
                "used_question_id": used_question_id,
                "referenced_values": [{"field_code": "minimum_staff", "value": 3}],
                "referenced_requirement_display_nos": [],
            },
            provider=self.name,
            model=self.model,
            input_tokens=10,
            output_tokens=20,
            latency_ms=3,
        )


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _messages(principal, settings, session_id: uuid.UUID):
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        return svc.messages.list_for_session(principal.tenant_id, session_id, limit=100)[0]


def _reply_calls(principal, settings, message_id: uuid.UUID):
    with session_scope(principal.tenant_id) as db:
        return db.execute(
            text(
                "SELECT status, prompt_version FROM llm_calls "
                "WHERE tenant_id = :tenant_id AND message_id = :message_id "
                "AND prompt_version LIKE 'assistant_reply/%' ORDER BY created_at"
            ),
            {"tenant_id": str(principal.tenant_id), "message_id": str(message_id)},
        ).fetchall()


def _prepare(settings, principal, content: str = MESSAGE) -> tuple[uuid.UUID, uuid.UUID]:
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, content)
    return session_id, message_id


def test_valid_llm_reply_is_used_and_recorded(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, message_id = _prepare(settings, principal)
    provider = ReplyProvider(mode="success")

    outcome = process_message(settings, principal, session_id, message_id, provider=provider)

    assert outcome.status.value == "COMPLETED"
    assistant = [row for row in _messages(principal, settings, session_id) if row.sender_type == "ASSISTANT"]
    assert len(assistant) == 1
    assert assistant[0].content_redacted.startswith("已记录夜班至少 3 个护士")
    calls = _reply_calls(principal, settings, message_id)
    assert [(row.status, row.prompt_version) for row in calls] == [("SUCCESS", "assistant_reply/v1.2.0")]


def test_retry_once_then_success(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, message_id = _prepare(settings, principal)
    provider = ReplyProvider(mode="fail_once")

    outcome = process_message(settings, principal, session_id, message_id, provider=provider)

    assert outcome.status.value == "COMPLETED"
    assert provider.reply_calls == 2
    assistant = [row for row in _messages(principal, settings, session_id) if row.sender_type == "ASSISTANT"]
    assert assistant[0].content_redacted.startswith("已记录夜班至少 3 个护士")
    assert [row.status for row in _reply_calls(principal, settings, message_id)] == [
        "FAILED",
        "SUCCESS",
    ]


def test_two_failures_fall_back_and_audit(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, message_id = _prepare(settings, principal)
    provider = ReplyProvider(mode="fail_always")

    outcome = process_message(settings, principal, session_id, message_id, provider=provider)

    assert outcome.status.value == "COMPLETED"
    assert provider.reply_calls == 2
    assistant = [row for row in _messages(principal, settings, session_id) if row.sender_type == "ASSISTANT"]
    assert assistant
    assert not assistant[0].content_redacted.startswith("已记录夜班至少 3 个护士")
    calls = _reply_calls(principal, settings, message_id)
    assert [row.status for row in calls] == ["FAILED", "FAILED"]
    with session_scope(principal.tenant_id) as db:
        actions = (
            db.execute(
                text(
                    "SELECT action FROM audit_events WHERE tenant_id = :tenant_id "
                    "AND resource_id = :message_id AND action = 'reply.fallback'"
                ),
                {"tenant_id": str(principal.tenant_id), "message_id": str(message_id)},
            )
            .scalars()
            .all()
        )
    assert actions == ["reply.fallback"]


def test_listening_creates_no_assistant_follow_up(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, message_id = _prepare(settings, principal, "先别问了，我想想。")
    provider = ReplyProvider(mode="success")

    outcome = process_message(settings, principal, session_id, message_id, provider=provider)

    assert outcome.status.value == "COMPLETED"
    assert provider.reply_calls == 0
    assistant = [row for row in _messages(principal, settings, session_id) if row.sender_type == "ASSISTANT"]
    assert assistant == []


def test_off_topic_never_calls_llm_reply(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, message_id = _prepare(settings, principal, "今天天气不错。")
    provider = ReplyProvider(mode="success")

    outcome = process_message(settings, principal, session_id, message_id, provider=provider)

    assert outcome.status.value == "COMPLETED"
    assert provider.reply_calls == 0
    assistant = [row for row in _messages(principal, settings, session_id) if row.sender_type == "ASSISTANT"]
    assert assistant
    assert "排班" in assistant[0].content_redacted


def test_out_of_scope_never_calls_llm_reply(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, message_id = _prepare(settings, principal, "发布班表并写入 HIS。")
    provider = ReplyProvider(mode="success")

    outcome = process_message(settings, principal, session_id, message_id, provider=provider)

    assert outcome.status.value == "COMPLETED"
    assert provider.reply_calls == 0
    assistant = [row for row in _messages(principal, settings, session_id) if row.sender_type == "ASSISTANT"]
    assert assistant
    assert "本期" in assistant[0].content_redacted


def test_sensitive_privacy_never_calls_llm_reply(principal_bundle) -> None:
    settings, principal = principal_bundle
    content = "请不要继续问这个了。"
    canned = {
        content: {
            "schema_version": "1.0",
            "primary_intent": "SENSITIVE_PRIVACY",
            "secondary_intents": [],
            "intent_evidence": [],
            "field_proposals": [],
            "requirement_references": [],
            "ambiguities": [],
            "risk_flags": [],
            "suggested_follow_up_dimensions": [],
        }
    }
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, content)
    provider = ReplyProvider(mode="success", canned=canned)

    outcome = process_message(settings, principal, session_id, message_id, provider=provider)

    assert outcome.status.value == "COMPLETED"
    assert provider.reply_calls == 0
    assistant = [row for row in _messages(principal, settings, session_id) if row.sender_type == "ASSISTANT"]
    assert assistant
    assert "排班" in assistant[0].content_redacted


def test_paused_session_rejects_new_message_without_reply(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, message_id = _prepare(settings, principal)
    provider = ReplyProvider(mode="success")
    process_message(settings, principal, session_id, message_id, provider=provider)
    assert provider.reply_calls == 1

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        svc.session_service.control(
            principal,
            session_id,
            SessionControlRequest(command=SessionControlCommand.PAUSE),
        )

    with pytest.raises(DomainError) as exc:
        send_message(settings, principal, session_id, "夜班至少 4 个护士。")
    assert exc.value.details.get("code") == "SESSION_PAUSED"
    assert provider.reply_calls == 1
