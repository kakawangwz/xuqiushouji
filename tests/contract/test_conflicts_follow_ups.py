"""Contract: conflict list/resolve and follow-up list/update.

Detection itself is covered by deterministic unit tests.  These contract tests
seed the rows that detection would create (two requirements in one session with
CONFLICT status) and exercise the HTTP contract only.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from roster_agent.infrastructure.db.models.conflict import Conflict, ConflictRequirement
from roster_agent.infrastructure.db.models.requirement import Requirement, RequirementStatusHistory
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def _requirement_ids(requirement: dict[str, object]) -> list[str]:
    ids = requirement.get("requirement_ids")
    assert isinstance(ids, list) and len(ids) >= 2, "fixture needs two requirements"
    return [str(item) for item in ids]


@pytest.fixture
def conflict_bundle(requirement_factory, principal_bundle):
    requirement = requirement_factory()
    _, principal = principal_bundle
    ids = _requirement_ids(requirement)[:2]
    with session_scope(principal.tenant_id) as db:
        rows = list(
            db.execute(
                select(Requirement).where(
                    Requirement.tenant_id == principal.tenant_id,
                    Requirement.id.in_([uuid.UUID(item) for item in ids]),
                )
            ).scalars()
        )
        assert len(rows) == 2, "fixture expected exactly two requirements"
        for row in rows:
            row.status = "CONFLICT"
        conflict = Conflict(
            tenant_id=principal.tenant_id,
            session_id=uuid.UUID(str(requirement["session_id"])),
            conflict_type="VALUE_CONFLICT",
            rule_code="R1_VALUE_CONFLICT_HARD",
            impact_level="HIGH",
            description="契约测试：同一范围内的最低人数不一致",
            detector_type="DETERMINISTIC",
            status="OPEN",
            resolution_question="请确认以哪一条为准。",
        )
        db.add(conflict)
        db.flush()
        for row in rows:
            db.add(
                ConflictRequirement(
                    tenant_id=principal.tenant_id,
                    conflict_id=conflict.id,
                    requirement_id=row.id,
                    requirement_version_no=row.current_version,
                    status_before_conflict="TO_CONFIRM",
                )
            )
            db.add(
                RequirementStatusHistory(
                    tenant_id=principal.tenant_id,
                    requirement_id=row.id,
                    version_no=row.current_version,
                    from_status="TO_CONFIRM",
                    to_status="CONFLICT",
                    reason_code="CONFLICT_DETECTED",
                    actor_type="SYSTEM",
                )
            )
        db.flush()
        conflict_id = str(conflict.id)
    versions_raw = requirement.get("versions")
    assert isinstance(versions_raw, dict), "fixture must expose requirement versions"
    return {
        "session_id": str(requirement["session_id"]),
        "conflict_id": conflict_id,
        "requirement_ids": ids,
        "versions": {item: int(str(versions_raw[item])) for item in ids},
    }


def test_conflict_list_returns_participants(
    api_client: TestClient, business_headers: dict[str, str], conflict_bundle
) -> None:
    response = api_client.get(
        f"{BASE}/sessions/{conflict_bundle['session_id']}/conflicts",
        headers=business_headers,
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    match = [item for item in items if item["conflict_id"] == conflict_bundle["conflict_id"]]
    assert match, "seeded conflict must be listed"
    conflict = match[0]
    assert conflict["status"] == "OPEN"
    assert conflict["impact_level"] == "HIGH"
    assert len(conflict["participants"]) == 2
    assert all(item["display_no"] for item in conflict["participants"])


def test_resolve_conflict_returns_to_confirm_and_records_summary(
    api_client: TestClient, business_headers: dict[str, str], conflict_bundle
) -> None:
    response = api_client.post(
        f"{BASE}/conflicts/{conflict_bundle['conflict_id']}/resolve",
        headers=business_headers,
        json={
            "resolution_summary": "以普通病区夜班 3 人为准",
            "resulting_requirement_ids": conflict_bundle["requirement_ids"],
            "expected_versions": conflict_bundle["versions"],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "RESOLVED"
    assert body["resolution_summary"] == "以普通病区夜班 3 人为准"
    for requirement_id in conflict_bundle["requirement_ids"]:
        detail = api_client.get(
            f"{BASE}/requirements/{requirement_id}", headers=business_headers
        )
        assert detail.status_code == 200, detail.text
        assert detail.json()["status"] == "TO_CONFIRM"


def test_resolve_conflict_with_stale_version_returns_409(
    api_client: TestClient, business_headers: dict[str, str], conflict_bundle
) -> None:
    stale_versions = {
        requirement_id: version + 99
        for requirement_id, version in conflict_bundle["versions"].items()
    }
    response = api_client.post(
        f"{BASE}/conflicts/{conflict_bundle['conflict_id']}/resolve",
        headers=business_headers,
        json={
            "resolution_summary": "过期版本不应生效",
            "resulting_requirement_ids": conflict_bundle["requirement_ids"],
            "expected_versions": stale_versions,
        },
    )
    assert response.status_code == 409
    assert response.json()["code"] == "VERSION_CONFLICT"


def test_follow_ups_list_contains_open_authority_source(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    response = api_client.get(
        f"{BASE}/sessions/{requirement['session_id']}/follow-ups",
        headers=business_headers,
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items, "policy-sensitive requirements should create follow-ups"
    assert any(
        item["follow_up_type"] == "AUTHORITY_SOURCE" and item["status"] == "OPEN"
        for item in items
    )


def test_follow_up_update_enforces_expected_status(
    api_client: TestClient, business_headers: dict[str, str], requirement_factory
) -> None:
    requirement = requirement_factory()
    listed = api_client.get(
        f"{BASE}/sessions/{requirement['session_id']}/follow-ups",
        headers=business_headers,
    )
    assert listed.status_code == 200, listed.text
    follow_up = next(
        item for item in listed.json()["items"] if item["status"] == "OPEN"
    )
    updated = api_client.patch(
        f"{BASE}/follow-ups/{follow_up['follow_up_id']}",
        headers=business_headers,
        json={"expected_status": "OPEN", "status": "RESOLVED"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "RESOLVED"

    stale = api_client.patch(
        f"{BASE}/follow-ups/{follow_up['follow_up_id']}",
        headers=business_headers,
        json={"expected_status": "OPEN", "status": "RESOLVED"},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"


def test_unknown_conflict_returns_404(
    api_client: TestClient, business_headers: dict[str, str]
) -> None:
    response = api_client.post(
        f"{BASE}/conflicts/{uuid.uuid4()}/resolve",
        headers=business_headers,
        json={
            "resolution_summary": "不存在",
            "resulting_requirement_ids": [],
            "expected_versions": {},
        },
    )
    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"
