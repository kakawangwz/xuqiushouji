"""Integration: one message captures multiple dimensions with locatable evidence (US1)."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.domain.enums import DimensionCode
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration

MESSAGE = (
    "普通病区夜班至少 3 个护士；连续夜班不超过 3 天，休息至少 11 小时；"
    "另外需要护士执业证。"
)


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def test_multi_dimension_message_creates_traceable_requirements(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    outcome = process_message(settings, principal, session_id, message_id)
    assert outcome.status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirements = svc.requirements.list_for_session(principal.tenant_id, session_id)
        assert len(requirements) >= 2, "multi-dimension input should create several requirements"
        dimensions = {requirement.dimension_code for requirement in requirements}
        assert DimensionCode.STAFFING_COVERAGE.value in dimensions
        assert len(dimensions) >= 2

        for requirement in requirements:
            assert requirement.status != "CONFIRMED", "no code path may auto-confirm"
            evidences = svc.evidences.list_for_requirement(principal.tenant_id, requirement.id)
            assert evidences, "every requirement needs at least one evidence row"
            user_evidences = [row for row in evidences if row.evidence_type == "USER_MESSAGE"]
            assert user_evidences
            for evidence in user_evidences:
                assert evidence.quote_redacted in MESSAGE
                assert evidence.requirement_version_no == requirement.current_version

        analysis = svc.analyses.latest_for_message(principal.tenant_id, message_id)
        assert analysis is not None
        assert analysis.analysis_status == "SUCCEEDED"
        fields = svc.analyses.fields_for(principal.tenant_id, analysis.id)
        assert {field.dimension_code for field in fields} == dimensions
