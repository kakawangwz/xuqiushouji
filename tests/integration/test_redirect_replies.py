"""Integration: OFF_TOPIC/OUT_OF_SCOPE/ASK_QUESTION redirect replies."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.infrastructure.db.session_factory import session_scope
from roster_agent.infrastructure.llm.providers.mock import MockProvider

pytestmark = pytest.mark.integration


class CapturingMock(MockProvider):
    def __init__(self) -> None:
        super().__init__()
        self.requests = []

    def analyze(self, request):
        self.requests.append(request)
        return super().analyze(request)


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _process(settings, principal, session_id, content, provider):
    message_id = send_message(settings, principal, session_id, content)
    assert (
        process_message(settings, principal, session_id, message_id, provider=provider).status.value
        == "COMPLETED"
    )


def _state(principal, settings, session_id):
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        messages = svc.messages.list_for_session(principal.tenant_id, session_id, limit=100)[0]
        return (
            svc.requirement_service.summaries(principal.tenant_id, session_id),
            [m for m in messages if m.sender_type == "ASSISTANT"],
            svc.nodes.list_for_session(principal.tenant_id, session_id),
        )


def test_off_topic_redirect_and_escalation_count(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    provider = CapturingMock()

    _process(settings, principal, session_id, "今天天气不错。", provider)
    _process(settings, principal, session_id, "股票怎么样？", provider)

    requirements, assistant, nodes = _state(principal, settings, session_id)
    assert requirements == []
    assert len(assistant) == 2
    assert all(node.status != "ASKED" for node in nodes)
    assert any("连续跑题次数：2" in request.user_content for request in provider.requests)


def test_out_of_scope_states_boundary(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    provider = CapturingMock()

    _process(settings, principal, session_id, "帮我直接发布班表。", provider)

    requirements, assistant, _nodes = _state(principal, settings, session_id)
    assert requirements == []
    assert assistant
    assert "不执行真实排班" in assistant[0].content_redacted


def test_ask_question_explains_without_creating_requirement(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    provider = CapturingMock()

    _process(settings, principal, session_id, "最低人数和目标人数有什么区别？", provider)

    requirements, assistant, _nodes = _state(principal, settings, session_id)
    assert requirements == []
    assert assistant
    assert "需求收集" in assistant[0].content_redacted


def test_redirect_llm_call_is_audited_with_redirect_prompt_prefix(principal_bundle) -> None:
    from sqlalchemy import text

    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    provider = CapturingMock()

    message_id = send_message(settings, principal, session_id, "今天天气不错。")
    assert (
        process_message(settings, principal, session_id, message_id, provider=provider).status.value
        == "COMPLETED"
    )

    with session_scope(principal.tenant_id) as db:
        versions = (
            db.execute(
                text(
                    "SELECT prompt_version FROM llm_calls WHERE tenant_id = :tenant_id "
                    "AND message_id = :message_id AND prompt_version LIKE 'redirect_reply/%'"
                ),
                {"tenant_id": str(principal.tenant_id), "message_id": str(message_id)},
            )
            .scalars()
            .all()
        )
    assert versions == ["redirect_reply/v1.1.0"]
