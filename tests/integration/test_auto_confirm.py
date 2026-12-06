"""Integration: USER_STATEMENT auto-confirmation for PAIN_POINT/GOAL."""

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

from roster_agent.domain.enums import (
    AuthorityStatus,
    ConfirmationMethod,
    ReasonCode,
    RequirementStatus,
    RequirementType,
)
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _process(settings, principal, session_id, content: str) -> None:
    message_id = send_message(settings, principal, session_id, content)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"


def _requirements(svc, tenant_id, session_id):
    return sorted(
        svc.requirement_service.summaries(tenant_id, session_id),
        key=lambda row: row.display_no,
    )


def test_pain_point_is_auto_confirmed_with_user_statement(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "我们现在是手工排班，很费时间且难度大")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        rows = _requirements(svc, principal.tenant_id, session_id)
        assert len(rows) == 1
        requirement = rows[0]
        assert requirement.requirement_type is RequirementType.PAIN_POINT
        assert requirement.status is RequirementStatus.CONFIRMED
        assert requirement.authority_status is AuthorityStatus.NOT_REQUIRED
        requirement_uuid = uuid.UUID(requirement.requirement_id)
        confirmation = svc.requirements.confirmation(principal.tenant_id, requirement_uuid, 1)
        assert confirmation is not None
        assert confirmation.confirmation_method == ConfirmationMethod.USER_STATEMENT.value
        history = svc.requirements.status_history(principal.tenant_id, requirement_uuid)
        assert any(row.reason_code == ReasonCode.USER_STATED.value for row in history)
        audits = (
            db.execute(
                text(
                    "SELECT action FROM audit_events WHERE tenant_id = :tenant_id "
                    "AND resource_id = :resource_id AND action = 'requirement.auto_confirmed'"
                ),
                {"tenant_id": str(principal.tenant_id), "resource_id": str(requirement_uuid)},
            )
            .scalars()
            .all()
        )
        assert audits == ["requirement.auto_confirmed"]
        events = (
            db.execute(
                text(
                    "SELECT event_type FROM session_events WHERE tenant_id = :tenant_id "
                    "AND session_id = :session_id AND event_type = 'requirement.confirmed'"
                ),
                {"tenant_id": str(principal.tenant_id), "session_id": str(session_id)},
            )
            .scalars()
            .all()
        )
        assert events == ["requirement.confirmed"]


def test_goal_is_auto_confirmed(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "希望减少人工排班时间，同时让夜班更公平")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        rows = _requirements(svc, principal.tenant_id, session_id)
        assert len(rows) == 1
        assert rows[0].requirement_type is RequirementType.GOAL
        assert rows[0].status is RequirementStatus.CONFIRMED


def test_business_rule_is_not_auto_confirmed(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "普通病区夜班至少 3 个护士")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        rows = _requirements(svc, principal.tenant_id, session_id)
        assert len(rows) == 1
        assert rows[0].requirement_type is not RequirementType.PAIN_POINT
        assert rows[0].status is RequirementStatus.TO_CONFIRM


def test_ambiguous_pain_point_is_not_auto_confirmed(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "现在可能是手工排班，很费时间")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        rows = _requirements(svc, principal.tenant_id, session_id)
        assert len(rows) == 1
        assert rows[0].status is not RequirementStatus.CONFIRMED


def test_unscoped_pain_points_remain_separate(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    _process(settings, principal, session_id, "我们现在是手工排班，很费时间")
    _process(settings, principal, session_id, "手工排班还要导 Excel，也很费时间")

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        rows = _requirements(svc, principal.tenant_id, session_id)
        assert len(rows) == 2
