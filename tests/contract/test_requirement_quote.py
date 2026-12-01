"""Contract: requirement list/detail expose a redacted source quote."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from roster_agent.application.container import build_services
from roster_agent.infrastructure.db.models.requirement import Requirement, RequirementVersion
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def _list(api_client: TestClient, headers: dict[str, str], session_id: str) -> list[dict]:
    response = api_client.get(f"{BASE}/sessions/{session_id}/requirements", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _detail(api_client: TestClient, headers: dict[str, str], requirement_id: str) -> dict:
    response = api_client.get(f"{BASE}/requirements/{requirement_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_list_and_detail_expose_the_same_source_quote(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    requirement_id = str(requirement["requirement_id"])
    item = next(
        row
        for row in _list(api_client, business_headers, str(requirement["session_id"]))
        if row["requirement_id"] == requirement_id
    )

    assert item["source_quote"]
    assert item["source_message_id"] == requirement["message_id"]
    assert "3" in item["source_quote"] or "护士" in item["source_quote"]

    detail = _detail(api_client, business_headers, requirement_id)
    assert detail["source_quote"] == item["source_quote"]
    assert detail["source_message_id"] == item["source_message_id"]


def test_requirement_without_evidence_returns_null_quote(
    api_client: TestClient,
    business_headers: dict[str, str],
    principal_bundle,
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    settings, principal = principal_bundle

    with session_scope(principal.tenant_id) as db:
        services = build_services(db, settings=settings)
        session_id = uuid.UUID(str(requirement["session_id"]))
        session = services.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        row = Requirement(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            display_no=services.requirements.next_display_no(principal.tenant_id, session_id),
            requirement_type="FUNCTIONAL",
            status="RECORDED",
            authority_status="NOT_REQUIRED",
            dimension_code="GOAL_SCOPE",
            current_version=1,
            created_by=principal.user_id,
        )
        services.requirements.add(row)
        services.requirements.add_version(
            RequirementVersion(
                tenant_id=principal.tenant_id,
                requirement_id=row.id,
                version_no=1,
                title="无证据需求",
                description="",
                scope_json={},
                constraint_type="UNDETERMINED",
                priority_status="AI_SUGGESTED",
                content_snapshot_json={},
                change_type="CREATED",
                source_message_id=None,
                changed_by=principal.user_id,
            )
        )
        no_evidence_id = str(row.id)

    detail = _detail(api_client, business_headers, no_evidence_id)
    assert detail["source_quote"] is None
    assert detail["source_message_id"] is None


def test_platform_admin_without_business_access_cannot_read_quote(
    api_client: TestClient,
    platform_one_headers: dict[str, str],
    requirement_factory,
) -> None:
    requirement = requirement_factory()
    response = api_client.get(
        f"{BASE}/requirements/{requirement['requirement_id']}",
        headers=platform_one_headers,
    )
    assert response.status_code == 404, response.text
    assert "source_quote" not in response.text

    listed = api_client.get(
        f"{BASE}/sessions/{requirement['session_id']}/requirements",
        headers=platform_one_headers,
    )
    assert listed.status_code == 404, listed.text
    assert "source_quote" not in listed.text
