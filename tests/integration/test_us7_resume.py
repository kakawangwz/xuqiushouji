"""Integration: scenario scoping and resume consistency (US7)."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.domain.enums import ScenarioType
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration

MESSAGE = "普通病区夜班至少 3 个护士。"


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def test_scenario_scoping_and_resume_consistency(principal_bundle) -> None:
    settings, principal = principal_bundle
    full_id = create_session(settings, principal, scenario=ScenarioType.NEW_SYSTEM)
    narrow_id = create_session(settings, principal, scenario=ScenarioType.LOCAL_OPTIMIZATION)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        full_nodes = svc.nodes.list_for_session(principal.tenant_id, full_id)
        narrow_nodes = svc.nodes.list_for_session(principal.tenant_id, narrow_id)
        assert full_nodes and narrow_nodes
        assert all(node.status != "NOT_APPLICABLE" for node in full_nodes)
        assert any(node.status == "NOT_APPLICABLE" for node in narrow_nodes), (
            "LOCAL_OPTIMIZATION must narrow the initial question plan"
        )

    message_id = send_message(settings, principal, narrow_id, MESSAGE)
    assert process_message(settings, principal, narrow_id, message_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        restore = svc.session_service.restore(principal, narrow_id)
        assert restore.session.session_id == str(narrow_id)
        assert restore.messages
        assert restore.requirements
        assert restore.question_plan.nodes
        assert restore.latest_report is None
        assert restore.consistency.message_order_contiguous is True
        assert restore.consistency.unprocessed_input_count == 0
        assert restore.consistency.failed_final_count == 0
        assert restore.consistency.consistent is True

        restore_again = svc.session_service.restore(principal, narrow_id)
        assert [m.message_id for m in restore.messages] == [
            m.message_id for m in restore_again.messages
        ]
        assert [m.message_order for m in restore.messages] == [
            m.message_order for m in restore_again.messages
        ]
