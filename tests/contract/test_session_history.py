"""Contract: session list/history, restore payload and scenario parameters (US7)."""

from __future__ import annotations

import uuid

import pytest

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def _create_session(api_client, headers: dict[str, str], scenario: str) -> dict:
    response = api_client.post(
        f"{BASE}/sessions",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "title": f"场景契约 {scenario} {uuid.uuid4().hex[:6]}",
            "template_code": "hospital_roster_general",
            "scenario_type": scenario,
            "scope": {"org_unit_labels": ["普通病区"]},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_session_list_restore_and_scenarios(
    api_client, business_headers: dict[str, str], requirement_factory
) -> None:
    fixture = requirement_factory()
    session_id = str(fixture["session_id"])

    restore = api_client.get(f"{BASE}/sessions/{session_id}/restore", headers=business_headers)
    assert restore.status_code == 200, restore.text
    body = restore.json()
    assert body["session"]["session_id"] == session_id
    assert body["messages"], "restore must return the conversation"
    assert body["requirements"], "restore must return the requirement ledger"
    assert body["question_plan"]["nodes"]
    assert body["latest_report"] is None
    consistency = body["consistency"]
    assert consistency["message_order_contiguous"] is True
    assert consistency["unprocessed_input_count"] == 0
    assert consistency["failed_final_count"] == 0
    assert consistency["consistent"] is True

    listed = api_client.get(f"{BASE}/sessions", headers=business_headers)
    assert listed.status_code == 200
    ids = [item["session_id"] for item in listed.json()["items"]]
    assert session_id in ids

    for scenario in ("NEW_SYSTEM", "REPLACE_LEGACY", "LOCAL_OPTIMIZATION"):
        created = _create_session(api_client, business_headers, scenario)
        assert created["scenario_type"] == scenario

    missing = api_client.get(f"{BASE}/sessions/{uuid.uuid4()}/restore", headers=business_headers)
    assert missing.status_code == 404
    assert missing.json()["code"] == "RESOURCE_NOT_FOUND"


def test_scope_and_scenario_change_recalculates_question_plan(
    api_client, business_headers: dict[str, str], requirement_factory
) -> None:
    fixture = requirement_factory()
    session_id = str(fixture["session_id"])
    session = api_client.get(f"{BASE}/sessions/{session_id}", headers=business_headers)
    assert session.status_code == 200
    session_body = session.json()
    plan = api_client.get(
        f"{BASE}/sessions/{session_id}/question-plan", headers=business_headers
    )
    assert plan.status_code == 200
    plan_body = plan.json()
    assert all(node["status"] != "NOT_APPLICABLE" for node in plan_body["nodes"])

    patched = api_client.patch(
        f"{BASE}/sessions/{session_id}",
        headers=business_headers,
        json={
            "expected_revision": session_body["revision"],
            "scenario_type": "LOCAL_OPTIMIZATION",
        },
    )
    assert patched.status_code == 200, patched.text
    patched_body = patched.json()
    assert patched_body["scenario_type"] == "LOCAL_OPTIMIZATION"
    assert patched_body["revision"] > session_body["revision"]

    plan_after = api_client.get(
        f"{BASE}/sessions/{session_id}/question-plan", headers=business_headers
    )
    assert plan_after.status_code == 200
    plan_after_body = plan_after.json()
    assert plan_after_body["plan_revision"] > plan_body["plan_revision"]
    assert any(node["status"] == "NOT_APPLICABLE" for node in plan_after_body["nodes"])

    scoped = api_client.patch(
        f"{BASE}/sessions/{session_id}",
        headers=business_headers,
        json={
            "expected_revision": patched_body["revision"],
            "scope": {"org_unit_codes": ["WARD_GENERAL"]},
        },
    )
    assert scoped.status_code == 200, scoped.text
    assert scoped.json()["scope"]["org_unit_codes"] == ["WARD_GENERAL"]

    denied = api_client.patch(
        f"{BASE}/sessions/{session_id}",
        headers=business_headers,
        json={
            "expected_revision": scoped.json()["revision"],
            "scope": {"org_unit_codes": ["ICU"]},
        },
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"
