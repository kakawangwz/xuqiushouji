"""Contract: emergency access request/approve/reject/execute (T159)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, text

from roster_agent.infrastructure.db.models.audit import AuditEvent
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def _audit(principal, request_id: str) -> list[AuditEvent]:
    with session_scope(principal.tenant_id) as db:
        stmt = select(AuditEvent).where(
            AuditEvent.tenant_id == principal.tenant_id,
            AuditEvent.resource_id == request_id,
        )
        return list(db.execute(stmt).scalars())


def _create(api_client, headers, requirement, *, key: str | None = None):
    return api_client.post(
        f"{BASE}/admin/emergency-access-requests",
        headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())},
        json={
            "resource_type": "REQUIREMENT",
            "resource_id": requirement["requirement_id"],
            "reason": "紧急排障需要查看需求原文",
        },
    )


def test_business_user_cannot_request_emergency_access(
    api_client, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = _create(api_client, business_headers, requirement)
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_emergency_access_requires_another_admin_and_is_single_use(
    api_client,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    _, principal = principal_bundle
    requirement = requirement_factory()
    key = str(uuid.uuid4())
    created = _create(api_client, platform_one_headers, requirement, key=key)
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]
    assert created.json()["status"] == "PENDING_APPROVAL"

    again = _create(api_client, platform_one_headers, requirement, key=key)
    assert again.status_code == 201
    assert again.json()["request_id"] == request_id

    own_approval = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/approve",
        headers=platform_one_headers,
        json={"expected_status": "PENDING_APPROVAL", "decision_note": "自批"},
    )
    assert own_approval.status_code == 403
    assert own_approval.json()["code"] == "FORBIDDEN"

    approved = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/approve",
        headers=platform_two_headers,
        json={"expected_status": "PENDING_APPROVAL", "decision_note": "同意紧急排障"},
    )
    assert approved.status_code == 200, approved.text
    approved_body = approved.json()
    assert approved_body["status"] == "APPROVED"
    assert approved_body["approved_by"]
    assert approved_body["expires_at"]

    stale = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/approve",
        headers=platform_two_headers,
        json={"expected_status": "PENDING_APPROVAL", "decision_note": "重复审批"},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"

    executed = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/execute",
        headers=platform_one_headers,
        json={"expected_status": "APPROVED"},
    )
    assert executed.status_code == 200, executed.text
    body = executed.json()
    assert body["request"]["status"] == "EXPIRED"
    assert body["resource"]["display_no"].startswith("REQ-")
    assert body["resource"]["requirement_id"] == requirement["requirement_id"]

    replay = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/execute",
        headers=platform_one_headers,
        json={"expected_status": "APPROVED"},
    )
    assert replay.status_code == 409
    assert replay.json()["code"] == "VERSION_CONFLICT"

    rows = _audit(principal, request_id)
    actions = {row.action for row in rows}
    assert {
        "emergency_access.requested",
        "emergency_access.approved",
        "admin.emergency_access",
    } <= actions
    access = next(row for row in rows if row.action == "admin.emergency_access")
    assert access.result_status == "SUCCESS"
    assert access.source_ip


def test_rejected_request_is_terminal(
    api_client,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    created = _create(api_client, platform_one_headers, requirement)
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]
    rejected = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/reject",
        headers=platform_two_headers,
        json={"expected_status": "PENDING_APPROVAL", "decision_note": "依据不足"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"
    executed = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/execute",
        headers=platform_one_headers,
        json={"expected_status": "APPROVED"},
    )
    assert executed.status_code == 409
    assert executed.json()["code"] == "VERSION_CONFLICT"


def test_expired_grant_is_refused_and_audited(
    api_client,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    _, principal = principal_bundle
    requirement = requirement_factory()
    created = _create(api_client, platform_one_headers, requirement)
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]
    approved = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/approve",
        headers=platform_two_headers,
        json={"expected_status": "PENDING_APPROVAL", "decision_note": "同意"},
    )
    assert approved.status_code == 200, approved.text

    with session_scope(principal.tenant_id) as db:
        db.execute(
            text(
                "UPDATE emergency_access_requests "
                "SET expires_at = now() - interval '1 minute' WHERE id = :id"
            ),
            {"id": request_id},
        )

    executed = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/execute",
        headers=platform_one_headers,
        json={"expected_status": "APPROVED"},
    )
    assert executed.status_code == 409, executed.text
    assert executed.json()["code"] == "EMERGENCY_ACCESS_EXPIRED"
    assert executed.json()["request"]["status"] == "EXPIRED"

    rows = _audit(principal, request_id)
    access = next(row for row in rows if row.action == "admin.emergency_access")
    assert access.result_status == "FAILURE"
    assert access.source_ip


def test_session_resource_access(
    api_client,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    created = api_client.post(
        f"{BASE}/admin/emergency-access-requests",
        headers={**platform_one_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "resource_type": "SESSION",
            "resource_id": requirement["session_id"],
            "reason": "紧急排障查看会话",
        },
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]
    approved = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/approve",
        headers=platform_two_headers,
        json={"expected_status": "PENDING_APPROVAL"},
    )
    assert approved.status_code == 200, approved.text
    executed = api_client.post(
        f"{BASE}/admin/emergency-access-requests/{request_id}/execute",
        headers=platform_one_headers,
        json={"expected_status": "APPROVED"},
    )
    assert executed.status_code == 200, executed.text
    resource = executed.json()["resource"]
    assert resource["session"]["session_id"] == requirement["session_id"]
    assert resource["messages"]
