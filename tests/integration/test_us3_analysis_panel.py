"""Integration: analysis read model exposes the full right-panel payload (US3)."""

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

pytestmark = pytest.mark.integration

MESSAGE = "普通病区夜班至少 4 个护士，这个还要问护理部，可能要调整。"


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def test_analysis_dto_is_complete(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        response = svc.analysis_query.get(principal, message_id)
        current = response.current
        assert current is not None
        assert current.primary_intent
        assert current.dimensions
        assert current.fields
        assert all(field.label_zh for field in current.fields if field.critical)
        assert current.ambiguities, "“可能” must surface as an ambiguity"
        assert "POSSIBLE_VALUE" in current.risk_flags
        assert "EXTERNAL_CONFIRMATION_REQUIRED" in current.risk_flags
        assert current.next_action is not None
        assert current.operation_types
        assert current.model_provider == "mock"
        assert current.prompt_version
        assert current.base_session_revision >= 1
        assert response.history
        assert response.history[-1].analysis_id == current.analysis_id
        assert current.corrections == []

        requirements = svc.requirements.list_for_session(principal.tenant_id, session_id)
        assert requirements
        follow_ups = [
            row
            for requirement in requirements
            for row in svc.follow_ups.list_for_requirement(principal.tenant_id, requirement.id)
        ]
        assert any(
            row.follow_up_type == "EXTERNAL_CONFIRMATION" and row.status == "OPEN"
            for row in follow_ups
        ), "EXTERNAL_CONFIRMATION_REQUIRED must create a follow-up"
