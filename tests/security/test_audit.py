"""Security: key operations append audit events with a controlled result_status.

``source_ip`` is asserted where the API captures it (login and message intake);
other actions record it when the caller supplies it (worker/report actions have
no request context).  Admin emergency access (T159) is covered end-to-end: the
execute step must append ``admin.emergency_access`` with ``result_status`` and
``source_ip``.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from roster_agent.application.container import build_services
from roster_agent.infrastructure.db.models.audit import AuditEvent
from roster_agent.infrastructure.db.session_factory import read_scope, session_scope

pytestmark = pytest.mark.security

BASE = "/api/v1"
BUSINESS_LOGIN = {"issuer": "local", "subject": "wang.nurse", "password": "Pilot-Ward-2026!"}
ALLOWED_RESULTS = {"SUCCESS", "FAILURE", "DENIED"}


def _audit(principal, *, action: str | None = None, resource_id: str | None = None):
    with session_scope(principal.tenant_id) as db:
        stmt = select(AuditEvent).where(AuditEvent.tenant_id == principal.tenant_id)
        if action is not None:
            stmt = stmt.where(AuditEvent.action == action)
        if resource_id is not None:
            stmt = stmt.where(AuditEvent.resource_id == resource_id)
        return list(db.execute(stmt).scalars())


def test_login_is_audited_with_source_ip(
    api_client: TestClient, business_headers: dict[str, str], principal_bundle
) -> None:
    # business_headers already logged in once; issue another explicit login.
    response = api_client.post(f"{BASE}/auth/login", json=BUSINESS_LOGIN)
    assert response.status_code == 200, response.text
    _, principal = principal_bundle
    rows = _audit(principal, action="auth.login")
    assert rows, "login must be audited"
    assert all(row.result_status in ALLOWED_RESULTS for row in rows)
    assert any(row.source_ip for row in rows), "login should record source_ip"


def test_confirm_and_correction_are_audited(
    api_client: TestClient,
    business_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    _, principal = principal_bundle
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])

    confirmed = api_client.post(
        f"{BASE}/requirements/{requirement_id}/confirm",
        headers=business_headers,
        json={
            "expected_version": int(requirement["version_no"]),
            "confirmation_method": "WEB_BUTTON",
            "confirmation_note": "审计覆盖",
        },
    )
    assert confirmed.status_code == 200, confirmed.text

    corrected = api_client.post(
        f"{BASE}/analyses/{requirement['analysis_id']}/corrections",
        headers=business_headers,
        json={
            "extracted_field_id": requirement["extracted_field_id"],
            "new_value": 5,
            "reason": "审计覆盖",
        },
    )
    assert corrected.status_code == 201, corrected.text

    confirm_rows = [
        row for row in _audit(principal, action="requirement.confirmed") if row.resource_id == requirement_id
    ]
    correction_rows = [
        row
        for row in _audit(principal, action="analysis.correction")
        if row.resource_id == str(requirement["analysis_id"])
    ]
    assert confirm_rows, "confirmation must be audited"
    assert correction_rows, "field corrections must be audited"
    assert all(row.result_status == "SUCCESS" for row in confirm_rows + correction_rows)
    assert all(row.source_ip for row in confirm_rows + correction_rows)


def test_authority_verification_is_audited(
    api_client: TestClient,
    policy_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    _, principal = principal_bundle
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])
    verified = api_client.post(
        f"{BASE}/requirements/{requirement_id}/authority-verifications",
        headers=policy_headers,
        json={
            "version_no": int(requirement["version_no"]),
            "source_reference": {
                "title": "护理部排班管理制度",
                "document_no": "HLB-2026-014",
                "version": "V2",
            },
            "verification_result": "AUTHORIZED_VERIFIED",
        },
    )
    assert verified.status_code == 201, verified.text
    rows = _audit(principal, action="authority.verified")
    matching = [row for row in rows if row.resource_id == requirement_id]
    assert matching
    assert all(row.result_status == "SUCCESS" for row in matching)
    assert all(row.actor_user_id is not None for row in matching)
    assert all(row.source_ip for row in matching)


def test_report_generation_is_audited(
    api_client: TestClient,
    business_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    settings, principal = principal_bundle
    requirement = requirement_factory()
    requested = api_client.post(
        f"{BASE}/sessions/{requirement['session_id']}/reports",
        headers={**business_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"report_type": "STAGE"},
    )
    assert requested.status_code == 202, requested.text
    with read_scope(principal.tenant_id, isolation="REPEATABLE READ") as db:
        services = build_services(db, settings=settings)
        snapshot = services.report_service.generate(
            principal.tenant_id, uuid.UUID(requested.json()["report_request_id"])
        )
        db.commit()
    rows = _audit(principal, action="report.generated", resource_id=str(snapshot.id))
    assert rows, "report generation must be audited"
    assert rows[0].result_status == "SUCCESS"


def test_controlled_deletion_chain_is_audited(
    api_client: TestClient,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    _, principal = principal_bundle
    requirement = requirement_factory()
    created = api_client.post(
        f"{BASE}/admin/deletions",
        headers={**platform_one_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "resource_type": "SESSION_CONTENT",
            "resource_ids": [requirement["session_id"]],
            "reason": "审计覆盖",
            "legal_basis": "测试依据",
            "retention_policy_version": "1.0",
        },
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]
    approved = api_client.post(
        f"{BASE}/admin/deletions/{request_id}/approve",
        headers={**platform_two_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"expected_status": "PENDING_APPROVAL", "approval_note": "审计覆盖"},
    )
    assert approved.status_code == 200, approved.text
    executed = api_client.post(
        f"{BASE}/admin/deletions/{request_id}/execute",
        headers={**platform_two_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"expected_status": "APPROVED", "confirmation": "EXECUTE"},
    )
    assert executed.status_code == 202, executed.text
    rows = _audit(principal, resource_id=request_id)
    actions = {row.action for row in rows}
    assert {"deletion.requested", "deletion.approved", "deletion.executed"} <= actions
    assert all(row.result_status == "SUCCESS" for row in rows)
    assert all(row.source_ip for row in rows)


def test_admin_emergency_access_is_audited(
    api_client: TestClient,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    _, principal = principal_bundle
    requirement = requirement_factory()
    created = api_client.post(
        f"{BASE}/admin/emergency-access-requests",
        headers={**platform_one_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "resource_type": "REQUIREMENT",
            "resource_id": requirement["requirement_id"],
            "reason": "审计覆盖",
        },
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]
    approved = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/approve",
        headers=platform_two_headers,
        json={"expected_status": "PENDING_APPROVAL", "decision_note": "同意"},
    )
    assert approved.status_code == 200, approved.text
    executed = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/execute",
        headers=platform_one_headers,
        json={"expected_status": "APPROVED"},
    )
    assert executed.status_code == 200, executed.text

    rows = _audit(principal, resource_id=request_id)
    actions = {row.action for row in rows}
    assert {
        "emergency_access.requested",
        "emergency_access.approved",
        "admin.emergency_access",
    } <= actions
    access = next(row for row in rows if row.action == "admin.emergency_access")
    assert access.result_status == "SUCCESS"
    assert access.source_ip


def test_audit_result_status_values_are_controlled(principal_bundle) -> None:
    _, principal = principal_bundle
    rows = _audit(principal)
    assert rows, "expected audit events from earlier operations"
    statuses = {row.result_status for row in rows}
    assert statuses <= ALLOWED_RESULTS
    assert "SUCCESS" in statuses
