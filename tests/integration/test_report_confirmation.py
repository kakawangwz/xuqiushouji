"""Integration: auto-confirmed pain points appear as CONFIRMED in reports."""

from __future__ import annotations

import uuid

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.domain.enums import ReportType
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def test_auto_confirmed_pain_point_is_confirmed_in_report(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, "我们现在是手工排班，很费时间且难度大")
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        request = svc.report_service.request(
            principal,
            session_id,
            report_type=ReportType.STAGE,
            requested_after_input_seq=None,
            idempotency_key=str(uuid.uuid4()),
        )
        snapshot = svc.report_service.generate(principal.tenant_id, uuid.UUID(request.report_request_id))
        assert snapshot.snapshot_json["status_counts"]["CONFIRMED"] == 1
        assert snapshot.snapshot_json["unresolved"]["unconfirmed_requirements"] == []
