"""Integration: dynamic next question, skip/defer, listening and resume (US4)."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.application.dto.api_models import SessionControlRequest
from roster_agent.domain.catalog import CRITICAL_FIELD_CODES
from roster_agent.domain.enums import DimensionCode, QuestionPlanAction, SessionStatus
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def test_skip_defer_listening_and_resume(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        # Every template question depends on Q-GOAL, so answer it first; then
        # skip/defer must move on to independent dimensions instead of blocking.
        goal = next(
            node
            for node in svc.nodes.list_for_session(principal.tenant_id, session_id)
            if node.question_id == "Q-GOAL"
        )
        expected = set((goal.answer_coverage_json or {}).get("expected_fields", []))
        assert expected
        svc.question_plans.update_coverage(
            session,
            dimension_code=DimensionCode.GOAL_SCOPE,
            covered_fields=expected,
            critical_fields=CRITICAL_FIELD_CODES,
        )
        first = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert first is not None and first.main.question_id != "Q-GOAL"
        skipped_id = first.main.question_id
        svc.question_plans.apply_action(
            session,
            action=QuestionPlanAction.SKIP,
            question_ids=[skipped_id],
            expected_plan_revision=session.question_plan_revision,
            reason="集成测试跳过",
        )
        second = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert second is not None and second.main.question_id != skipped_id
        deferred_id = second.main.question_id
        svc.question_plans.apply_action(
            session,
            action=QuestionPlanAction.DEFER,
            question_ids=[deferred_id],
            expected_plan_revision=session.question_plan_revision,
            reason="集成测试延后",
        )
        third = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert third is not None
        assert third.main.question_id not in {skipped_id, deferred_id}

    message_id = send_message(settings, principal, session_id, "先别问了，我想想。")
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.status == SessionStatus.LISTENING.value
        messages = svc.messages.list_for_session(principal.tenant_id, session_id, limit=100)[0]
        user_messages = [row for row in messages if row.sender_type == "USER"]
        assistant_messages = [row for row in messages if row.sender_type == "ASSISTANT"]
        assert len(user_messages) == 1
        assert assistant_messages == [], "LISTENING must not auto-ask a follow-up"

        resumed = svc.session_service.control(
            principal,
            session_id,
            SessionControlRequest(
                command="RESUME",
                expected_session_revision=session.revision,
                reason="集成测试恢复",
            ),
        )
        assert resumed.status == SessionStatus.COLLECTING.value
