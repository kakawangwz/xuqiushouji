"""Integration: two-step confirmation/withdrawal via chat (FR-023/027)."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.domain.enums import RequirementStatus
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _only_requirement(svc, tenant_id, session_id):
    rows = svc.requirement_service.summaries(tenant_id, session_id)
    assert len(rows) == 1
    return rows[0]


def _process(settings, principal, session_id, content: str) -> None:
    message_id = send_message(settings, principal, session_id, content)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"


def test_confirm_accepts_after_explicit_decision(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士。")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert requirement.status is RequirementStatus.TO_CONFIRM

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "CONFIRM"
        assert requirement.status is RequirementStatus.TO_CONFIRM

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is None
        assert requirement.status is RequirementStatus.CONFIRMED


def test_reject_keeps_status(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士。")
    _process(settings, principal, session_id, "确认。")
    _process(settings, principal, session_id, "不，按之前的。")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is None
        assert requirement.status is RequirementStatus.TO_CONFIRM


def test_withdraw_requires_confirmation(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士。")

    _process(settings, principal, session_id, "取消这条需求。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "WITHDRAW"
        assert requirement.status is RequirementStatus.TO_CONFIRM

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is None
        assert requirement.status is RequirementStatus.WITHDRAWN


def test_control_message_keeps_pending_confirmation(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士。")
    _process(settings, principal, session_id, "确认。")

    _process(settings, principal, session_id, "先别问了，我想想。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "CONFIRM"
        assert requirement.status is RequirementStatus.TO_CONFIRM

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assert requirement.status is RequirementStatus.CONFIRMED


def test_withdraw_intent_supersedes_pending_confirmation(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士。")
    _process(settings, principal, session_id, "确认。")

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


def test_confirm_uses_explicit_requirement_number_with_multiple_candidates(
    principal_bundle,
) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "我们现在是手工排班，很费时间且难度大")
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士。")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        rows = sorted(
            svc.requirement_service.summaries(principal.tenant_id, session_id),
            key=lambda row: row.display_no,
        )
        target = next(row for row in rows if row.status is RequirementStatus.TO_CONFIRM)
        assert sum(row.status is RequirementStatus.TO_CONFIRM for row in rows) == 1

    _process(settings, principal, session_id, f"确认 {target.display_no}。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None and session.pending_action_json is not None
        assert session.pending_action_json["kind"] == "CONFIRM"
        assert session.pending_action_json["display_no"] == target.display_no

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        rows = svc.requirement_service.summaries(principal.tenant_id, session_id)
        confirmed = next(row for row in rows if row.display_no == target.display_no)
        assert confirmed.status is RequirementStatus.CONFIRMED


def test_failed_confirmation_is_not_reported_as_performed(principal_bundle) -> None:
    import uuid

    from roster_agent.application.dto.api_models import PatchRequirementRequest

    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士。")
    _process(settings, principal, session_id, "确认。")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        svc.requirement_service.update(
            principal,
            uuid.UUID(requirement.requirement_id),
            PatchRequirementRequest(expected_version=requirement.version_no, title="外部修改后的标题"),
        )

    _process(settings, principal, session_id, "确认。")
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        requirement = _only_requirement(svc, principal.tenant_id, session_id)
        assistant = [
            row
            for row in svc.messages.list_for_session(principal.tenant_id, session_id, limit=100)[0]
            if row.sender_type == "ASSISTANT"
        ]
        assert session is not None and session.pending_action_json is None
        assert requirement.status is RequirementStatus.TO_CONFIRM
        assert assistant
        assert "没有成功" in assistant[-1].content_redacted
