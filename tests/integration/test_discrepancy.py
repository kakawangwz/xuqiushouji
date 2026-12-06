"""Integration: discrepancy question, confirm/reject and revert."""

from __future__ import annotations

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

from roster_agent.domain.enums import ReasonCode, RequirementStatus
from roster_agent.infrastructure.db.session_factory import session_scope
from roster_agent.infrastructure.llm.providers.mock import MockProvider, build_proposal

pytestmark = pytest.mark.integration

BASE = "普通病区夜班至少 2 个护士。"
CHANGE = "普通病区夜班从 2 个改成 3 个。"


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _process(settings, principal, session_id, content: str, provider=None) -> None:
    message_id = send_message(settings, principal, session_id, content)
    assert (
        process_message(settings, principal, session_id, message_id, provider=provider).status.value
        == "COMPLETED"
    )


def _only_requirement(svc, tenant_id, session_id):
    rows = svc.requirement_service.summaries(tenant_id, session_id)
    assert len(rows) == 1
    return rows[0]


def _fields(svc, tenant_id, requirement_id, version_no):
    return svc.requirements.field_values(tenant_id, uuid.UUID(requirement_id), version_no)


def _prepare_discrepancy(settings, principal):
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, BASE)
    _process(settings, principal, session_id, CHANGE)
    return session_id


def test_confirm_accepts_latest_value(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = _prepare_discrepancy(settings, principal)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "DISCREPANCY"
        assert requirement.status is RequirementStatus.TO_CONFIRM

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is None
        assert requirement.status is RequirementStatus.CONFIRMED
        values = _fields(svc, principal.tenant_id, requirement.requirement_id, requirement.version_no)
        assert any(
            row.field_code == "minimum_staff" and int(row.normalized_value_json) == 3 for row in values
        )


def test_reject_restores_previous_value(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = _prepare_discrepancy(settings, principal)

    _process(settings, principal, session_id, "不，按之前的。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is None
        assert requirement.status is RequirementStatus.TO_CONFIRM
        values = _fields(svc, principal.tenant_id, requirement.requirement_id, requirement.version_no)
        assert any(
            row.field_code == "minimum_staff" and int(row.normalized_value_json) == 2 for row in values
        )
        history = svc.requirements.status_history(principal.tenant_id, uuid.UUID(requirement.requirement_id))
        assert any(row.reason_code == ReasonCode.USER_REJECTED_CHANGE.value for row in history)
        audits = (
            db.execute(
                text(
                    "SELECT action FROM audit_events WHERE tenant_id = :tenant_id "
                    "AND resource_id = :resource_id AND action = 'requirement.reverted'"
                ),
                {
                    "tenant_id": str(principal.tenant_id),
                    "resource_id": str(requirement.requirement_id),
                },
            )
            .scalars()
            .all()
        )
        assert audits == ["requirement.reverted"]


def test_unrelated_message_clears_pending(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = _prepare_discrepancy(settings, principal)

    _process(settings, principal, session_id, "普通病区白班需要 2 个护士。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is None


def test_unclear_decision_keeps_pending(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = _prepare_discrepancy(settings, principal)

    payload = build_proposal("确认。")
    payload["primary_intent"] = "CONFIRM_REQUIREMENT"
    payload["secondary_intents"] = []
    payload["confirmation_decision"] = "UNCLEAR"
    provider = MockProvider(canned={"嗯？": payload})
    _process(settings, principal, session_id, "嗯？", provider=provider)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "DISCREPANCY"
        assert requirement.status is RequirementStatus.TO_CONFIRM


def test_pending_action_is_not_shared_across_sessions(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_a = _prepare_discrepancy(settings, principal)
    session_b = create_session(settings, principal)

    _process(settings, principal, session_b, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        a = svc.sessions.get(principal.tenant_id, session_a)
        b = svc.sessions.get(principal.tenant_id, session_b)
        assert a is not None and a.pending_action_json is not None
        assert b is not None and b.pending_action_json is None


def test_control_message_keeps_pending_discrepancy(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = _prepare_discrepancy(settings, principal)

    _process(settings, principal, session_id, "先别问了，我想想。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "DISCREPANCY"

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert requirement.status is RequirementStatus.CONFIRMED


def test_withdraw_intent_supersedes_pending_discrepancy(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = _prepare_discrepancy(settings, principal)

    _process(settings, principal, session_id, "取消这条需求。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "WITHDRAW"

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert requirement.status is RequirementStatus.WITHDRAWN


def test_same_turn_confirm_and_modify_asks_discrepancy_for_new_version(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, BASE)

    _process(settings, principal, session_id, "确认，夜班从 2 个改成 3 个。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "DISCREPANCY"
        assert session.pending_action_json["version_no"] == requirement.version_no
        assert session.pending_action_json["new_value"] == 3
        assert requirement.status is RequirementStatus.TO_CONFIRM

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert requirement.status is RequirementStatus.CONFIRMED
        values = _fields(svc, principal.tenant_id, requirement.requirement_id, requirement.version_no)
        assert any(
            row.field_code == "minimum_staff" and int(row.normalized_value_json) == 3 for row in values
        )


def test_reject_does_not_orphan_a_version_when_status_changed(principal_bundle) -> None:
    import uuid

    from roster_agent.application.dto.api_models import StatusCommandRequest

    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, BASE)
    _process(settings, principal, session_id, "确认。")
    _process(settings, principal, session_id, "确认。")
    _process(settings, principal, session_id, CHANGE)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "DISCREPANCY"
        assert session.pending_action_json["status_before"] == "CONFIRMED"
        version_before = requirement.version_no
        svc.requirement_service.status_command(
            principal,
            uuid.UUID(requirement.requirement_id),
            StatusCommandRequest(
                expected_version=version_before,
                target_status=RequirementStatus.TO_CLARIFY,
                reason="外部状态变更测试",
            ),
        )
        svc.sessions.touch(svc.sessions.get(principal.tenant_id, session_id))

    _process(settings, principal, session_id, "不，按之前的。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert requirement.status is RequirementStatus.TO_CLARIFY
        assert requirement.version_no == version_before
        versions = svc.requirements.versions(principal.tenant_id, uuid.UUID(requirement.requirement_id))
        assert [row.version_no for row in versions] == list(range(version_before, 0, -1))
