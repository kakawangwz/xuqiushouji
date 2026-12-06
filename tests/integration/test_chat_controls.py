"""Integration: chat LISTEN/RESUME/REPORT/CLOSE controls (FR-031/032/033/034)."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.domain.enums import SessionStatus
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _messages(svc, tenant_id, session_id):
    return svc.messages.list_for_session(tenant_id, session_id, limit=100)[0]


def test_listen_resume_report_and_close(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)

    message_id = send_message(settings, principal, session_id, "先别问了，我想想。")
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.status == SessionStatus.LISTENING.value
        assert [
            m for m in _messages(svc, principal.tenant_id, session_id) if m.sender_type == "ASSISTANT"
        ] == []

    message_id = send_message(settings, principal, session_id, "好了，继续。")
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.status in {SessionStatus.COLLECTING.value, SessionStatus.CLARIFYING.value}
        assert [m for m in _messages(svc, principal.tenant_id, session_id) if m.sender_type == "ASSISTANT"]

    report_message_id = send_message(settings, principal, session_id, "生成报告。")
    assert process_message(settings, principal, session_id, report_message_id).status.value == "COMPLETED"
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        request = svc.reports.request_by_idempotency(
            principal.tenant_id, session_id, f"report:{report_message_id}"
        )
        assert request is not None

    before_close = None
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        before_close = len(
            [m for m in _messages(svc, principal.tenant_id, session_id) if m.sender_type == "ASSISTANT"]
        )
    close_message_id = send_message(settings, principal, session_id, "就到这里，结束吧。")
    assert process_message(settings, principal, session_id, close_message_id).status.value == "COMPLETED"
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.status == SessionStatus.CLOSED.value
        after_close = len(
            [m for m in _messages(svc, principal.tenant_id, session_id) if m.sender_type == "ASSISTANT"]
        )
        assert after_close == before_close, "CLOSE must not create an assistant message"


def test_chat_skip_emits_plan_event_and_audit(principal_bundle) -> None:
    from sqlalchemy import text

    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, "普通病区夜班至少 3 个护士。")
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    skip_id = send_message(settings, principal, session_id, "这个问题跳过。")
    assert process_message(settings, principal, session_id, skip_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        events = (
            db.execute(
                text(
                    "SELECT event_type FROM session_events WHERE tenant_id = :tenant_id "
                    "AND session_id = :session_id AND event_type = 'question_plan.updated'"
                ),
                {"tenant_id": str(principal.tenant_id), "session_id": str(session_id)},
            )
            .scalars()
            .all()
        )
        audits = (
            db.execute(
                text(
                    "SELECT action FROM audit_events WHERE tenant_id = :tenant_id "
                    "AND resource_type = 'SESSION' AND action = 'question_plan.updated'"
                ),
                {"tenant_id": str(principal.tenant_id)},
            )
            .scalars()
            .all()
        )
    assert events
    assert audits
