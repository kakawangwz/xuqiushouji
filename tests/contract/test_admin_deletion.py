"""Contract: controlled deletion, idempotency and separation of duties (FR-042)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from roster_agent.infrastructure.db.models.audit import AuditEvent
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.contract

BASE = "/api/v1"
REDACTED_MESSAGE = "[内容已按受控删除流程清除]"


def _create(
    client: TestClient,
    headers: dict[str, str],
    session_id: str,
    key: str | None = None,
):
    return client.post(
        f"{BASE}/admin/deletions",
        headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())},
        json={
            "resource_type": "SESSION_CONTENT",
            "resource_ids": [session_id],
            "reason": "契约测试：到期清理",
            "legal_basis": "测试书面依据",
            "retention_policy_version": "1.0",
        },
    )


def _approve(
    client: TestClient,
    headers: dict[str, str],
    request_id: str,
    expected: str = "PENDING_APPROVAL",
):
    return client.post(
        f"{BASE}/admin/deletions/{request_id}/approve",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"expected_status": expected, "approval_note": "契约测试审批"},
    )


def _reject(client: TestClient, headers: dict[str, str], request_id: str):
    return client.post(
        f"{BASE}/admin/deletions/{request_id}/reject",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"expected_status": "PENDING_APPROVAL", "rejection_reason": "依据不足"},
    )


def _execute(
    client: TestClient,
    headers: dict[str, str],
    request_id: str,
    expected: str = "APPROVED",
):
    return client.post(
        f"{BASE}/admin/deletions/{request_id}/execute",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"expected_status": expected, "confirmation": "EXECUTE"},
    )


def test_business_user_cannot_request_deletion(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = _create(api_client, business_headers, str(requirement["session_id"]))
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_tenant_admin_creates_idempotent_request(
    api_client: TestClient,
    tenant_admin_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    session_id = str(requirement["session_id"])
    key = str(uuid.uuid4())
    first = _create(api_client, tenant_admin_headers, session_id, key)
    second = _create(api_client, tenant_admin_headers, session_id, key)
    assert first.status_code == second.status_code == 201
    assert first.json()["request_id"] == second.json()["request_id"]
    assert first.json()["status"] == "PENDING_APPROVAL"


def test_tenant_admin_cannot_approve(
    api_client: TestClient,
    tenant_admin_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    created = _create(api_client, tenant_admin_headers, str(requirement["session_id"]))
    assert created.status_code == 201, created.text
    response = _approve(
        api_client, tenant_admin_headers, created.json()["request_id"]
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_platform_admin_cannot_decide_own_request_and_another_admin_executes(
    api_client: TestClient,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    tenant_admin_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    requirement = requirement_factory()
    session_id = str(requirement["session_id"])
    created = _create(api_client, platform_one_headers, session_id)
    assert created.status_code == 201, created.text
    request_id = created.json()["request_id"]

    own = _approve(api_client, platform_one_headers, request_id)
    assert own.status_code == 403
    assert own.json()["code"] == "FORBIDDEN"

    approved = _approve(api_client, platform_two_headers, request_id)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"

    executed = _execute(api_client, platform_two_headers, request_id)
    assert executed.status_code == 202, executed.text
    body = executed.json()
    assert body["status"] == "SUCCEEDED"
    assert body["result"]["messages"] >= 1

    message = api_client.get(
        f"{BASE}/messages/{requirement['message_id']}", headers=tenant_admin_headers
    )
    assert message.status_code == 200, message.text
    assert message.json()["content_redacted"] == REDACTED_MESSAGE

    requirements = api_client.get(
        f"{BASE}/sessions/{session_id}/requirements", headers=tenant_admin_headers
    )
    assert requirements.status_code == 200, requirements.text
    assert requirements.json()["stats"]["total"] >= 1

    _, principal = principal_bundle
    with session_scope(principal.tenant_id) as db:
        actions = set(
            db.execute(
                select(AuditEvent.action).where(
                    AuditEvent.tenant_id == principal.tenant_id,
                    AuditEvent.resource_type == "DELETION_REQUEST",
                    AuditEvent.resource_id == request_id,
                )
            ).scalars()
        )
    assert {"deletion.requested", "deletion.approved", "deletion.executed"} <= actions


def test_execute_with_wrong_expected_status_returns_409(
    api_client: TestClient,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    created = _create(api_client, platform_one_headers, str(requirement["session_id"]))
    request_id = created.json()["request_id"]
    approved = _approve(api_client, platform_two_headers, request_id)
    assert approved.status_code == 200, approved.text

    stale = _execute(api_client, platform_two_headers, request_id, expected="PENDING_APPROVAL")
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"

    executed = _execute(api_client, platform_two_headers, request_id)
    assert executed.status_code == 202, executed.text
    assert executed.json()["status"] == "SUCCEEDED"


def test_reject_flow_is_terminal(
    api_client: TestClient,
    platform_one_headers: dict[str, str],
    platform_two_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    created = _create(api_client, platform_one_headers, str(requirement["session_id"]))
    request_id = created.json()["request_id"]
    rejected = _reject(api_client, platform_two_headers, request_id)
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"

    after = _approve(api_client, platform_two_headers, request_id)
    assert after.status_code == 409
    assert after.json()["code"] == "VERSION_CONFLICT"
