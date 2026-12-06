"""Contract: report request, generation, markdown and snapshot immutability.

The report worker is exercised in-process so the assertions do not depend on a
running Celery worker; the API endpoints under test are the real ones.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from roster_agent.application.container import build_services
from roster_agent.infrastructure.db.models.audit import AuditEvent
from roster_agent.infrastructure.db.session_factory import read_scope, session_scope

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def _request_report(client: TestClient, headers: dict[str, str], session_id: str, key: str | None = None):
    return client.post(
        f"{BASE}/sessions/{session_id}/reports",
        headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())},
        json={"report_type": "STAGE"},
    )


def _generate(settings, principal, request_id: str):
    with read_scope(principal.tenant_id, isolation="REPEATABLE READ") as db:
        services = build_services(db, settings=settings)
        snapshot = services.report_service.generate(principal.tenant_id, uuid.UUID(request_id))
        db.commit()
    return snapshot


def test_report_request_requires_idempotency_key(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = api_client.post(
        f"{BASE}/sessions/{requirement['session_id']}/reports",
        headers=business_headers,
        json={"report_type": "STAGE"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_ARGUMENT"


def test_report_request_is_idempotent(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    key = str(uuid.uuid4())
    first = _request_report(api_client, business_headers, str(requirement["session_id"]), key)
    second = _request_report(api_client, business_headers, str(requirement["session_id"]), key)
    assert first.status_code == second.status_code == 202
    assert first.json()["report_request_id"] == second.json()["report_request_id"]


def test_report_generation_markdown_and_unresolved_metadata(
    api_client: TestClient,
    business_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    settings, principal = principal_bundle
    requirement = requirement_factory()
    session_id = str(requirement["session_id"])
    requested = _request_report(api_client, business_headers, session_id)
    assert requested.status_code == 202, requested.text
    request_id = requested.json()["report_request_id"]
    snapshot = _generate(settings, principal, request_id)

    status = api_client.get(f"{BASE}/report-requests/{request_id}", headers=business_headers)
    assert status.status_code == 200, status.text
    assert status.json()["status"] == "SUCCEEDED"
    assert status.json()["error_code"] is None

    listed = api_client.get(f"{BASE}/sessions/{session_id}/reports", headers=business_headers)
    assert listed.status_code == 200, listed.text
    reports = listed.json()
    assert len(reports) == 1
    summary = reports[0]
    assert summary["report_id"] == str(snapshot.id)
    assert summary["report_version"] == 1
    assert summary["unresolved_total"] >= 1
    assert summary["collection_complete"] is False

    markdown = api_client.get(f"{BASE}/reports/{snapshot.id}/markdown", headers=business_headers)
    assert markdown.status_code == 200, markdown.text
    body = markdown.json()
    assert "STAGE" in body["content_md"]
    assert "报告" in body["content_md"]
    assert len(body["content_hash"]) == 64

    with session_scope(principal.tenant_id) as db:
        exported = list(
            db.execute(
                select(AuditEvent).where(
                    AuditEvent.action == "report.exported",
                    AuditEvent.resource_id == str(snapshot.id),
                )
            ).scalars()
        )
    assert exported, "Markdown export must be audited (FR-037)"
    assert exported[0].result_status == "SUCCESS"
    assert exported[0].source_ip

    detail = api_client.get(f"{BASE}/reports/{snapshot.id}", headers=business_headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["snapshot"]["report"]["version"] == 1


def test_report_snapshot_is_immutable_after_later_changes(
    api_client: TestClient,
    business_headers: dict[str, str],
    requirement_factory,
    principal_bundle,
) -> None:
    settings, principal = principal_bundle
    requirement = requirement_factory()
    session_id = str(requirement["session_id"])
    requirement_id = str(requirement["requirement_id"])

    first_request = _request_report(api_client, business_headers, session_id)
    first_snapshot = _generate(settings, principal, first_request.json()["report_request_id"])
    v1 = api_client.get(f"{BASE}/reports/{first_snapshot.id}/markdown", headers=business_headers).json()

    patched = api_client.patch(
        f"{BASE}/requirements/{requirement_id}",
        headers=business_headers,
        json={
            "expected_version": int(requirement["version_no"]),
            "title": "契约测试-报告后修改",
            "change_reason": "报告不可变测试",
        },
    )
    assert patched.status_code == 200, patched.text

    second_request = _request_report(api_client, business_headers, session_id)
    _generate(settings, principal, second_request.json()["report_request_id"])
    versions = api_client.get(f"{BASE}/sessions/{session_id}/reports", headers=business_headers).json()
    assert [item["report_version"] for item in versions] == [1, 2]
    v1_again = api_client.get(f"{BASE}/reports/{first_snapshot.id}/markdown", headers=business_headers).json()
    assert v1_again["content_hash"] == v1["content_hash"]


def test_unknown_report_returns_404(api_client: TestClient, business_headers: dict[str, str]) -> None:
    response = api_client.get(f"{BASE}/reports/{uuid.uuid4()}", headers=business_headers)
    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"
