"""Integration: correct -> confirm -> withdraw keeps authority status untouched (US2)."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.application.dto.api_models import (
    ConfirmRequirementRequest,
    PatchRequirementRequest,
    WithdrawRequirementRequest,
)
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration

MESSAGE = "普通病区夜班至少 3 个护士。"


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def test_correct_confirm_withdraw(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirements = svc.requirements.list_for_session(principal.tenant_id, session_id)
        assert requirements
        requirement = requirements[0]
        requirement_id = requirement.id
        original_authority = requirement.authority_status
        assert original_authority == "TO_VERIFY"

        updated = svc.requirement_service.update(
            principal,
            requirement_id,
            PatchRequirementRequest(
                expected_version=requirement.current_version,
                title="普通病区夜班至少 3 个护士（已纠正）",
                change_reason="集成测试纠正",
            ),
        )
        assert updated.current_version == 2

        confirmed = svc.requirement_service.confirm(
            principal,
            requirement_id,
            ConfirmRequirementRequest(
                expected_version=2,
                confirmation_method="WEB_BUTTON",
                confirmation_note="描述准确",
            ),
        )
        assert confirmed.status == "CONFIRMED"
        assert confirmed.authority_status == original_authority

        withdrawn = svc.requirement_service.withdraw(
            principal,
            requirement_id,
            WithdrawRequirementRequest(expected_version=2, reason="集成测试撤回"),
        )
        assert withdrawn.status == "WITHDRAWN"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        versions = svc.requirements.versions(principal.tenant_id, requirement_id)
        assert [version.version_no for version in versions] == [2, 1]
        assert svc.requirements.confirmation(principal.tenant_id, requirement_id, 2) is not None
        history = svc.requirements.status_history(principal.tenant_id, requirement_id)
        assert {"CONFIRMED", "WITHDRAWN"} <= {row.to_status for row in history}
        active = svc.requirements.list_for_session(
            principal.tenant_id, session_id, include_withdrawn=False
        )
        assert all(row.id != requirement_id for row in active)
