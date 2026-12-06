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
        # Pick the first FIELDS question that has extra expected fields. Mark
        # earlier script questions done so this node is the current question,
        # then answer only its required fields; the plan must offer targeted
        # follow-ups and advance after the cap instead of repeating the full
        # question. This keeps the test independent of a specific template.
        nodes = svc.nodes.list_for_session(principal.tenant_id, session_id)
        chosen_index = next(
            index
            for index, node in enumerate(nodes)
            if (node.answer_coverage_json or {}).get("completion_mode", "FIELDS") == "FIELDS"
            and set((node.answer_coverage_json or {}).get("required_fields", []))
            < set((node.answer_coverage_json or {}).get("expected_fields", []))
        )
        goal = nodes[chosen_index]
        for node in nodes[:chosen_index]:
            node.status = "ENOUGH_INFO"
        coverage = goal.answer_coverage_json or {}
        required = set(coverage.get("required_fields", []))
        expected = set(coverage.get("expected_fields", []))
        assert required
        initial = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert initial is not None and initial.main.question_id == goal.question_id
        svc.question_plans.mark_asked(session, initial)
        svc.question_plans.update_coverage(
            session,
            dimension_code=DimensionCode(goal.dimension_code),
            covered_fields=required,
            critical_fields=CRITICAL_FIELD_CODES,
        )
        follow_up = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert follow_up is not None
        assert follow_up.main.question_id == goal.question_id
        assert follow_up.is_follow_up is True
        assert set(follow_up.missing_fields) == expected - required

        svc.question_plans.mark_asked(session, follow_up)
        second_follow_up = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert second_follow_up is not None
        assert second_follow_up.main.question_id == goal.question_id
        svc.question_plans.mark_asked(session, second_follow_up)
        after_cap = svc.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        assert after_cap is not None and after_cap.main.question_id != goal.question_id
        first = after_cap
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
