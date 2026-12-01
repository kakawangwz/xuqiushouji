"""Contract: question plan GET/PATCH and session controls (US4)."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def test_question_plan_and_session_controls(
    api_client, business_headers: dict[str, str], requirement_factory
) -> None:
    fixture = requirement_factory()
    session_id = str(fixture["session_id"])

    plan = api_client.get(
        f"{BASE}/sessions/{session_id}/question-plan", headers=business_headers
    )
    assert plan.status_code == 200, plan.text
    plan_body = plan.json()
    assert plan_body["plan_revision"] >= 1
    assert plan_body["nodes"]
    node = plan_body["nodes"][0]
    assert "missing_fields" in node
    assert "partial" in node
    assert "follow_up_asks" in node
    assert isinstance(node["missing_fields"], list)

    deferred = api_client.patch(
        f"{BASE}/sessions/{session_id}/question-plan",
        headers=business_headers,
        json={
            "expected_question_plan_revision": plan_body["plan_revision"],
            "action": "DEFER",
            "question_ids": [node["question_id"]],
            "reason": "契约测试延后",
        },
    )
    assert deferred.status_code == 200, deferred.text
    deferred_body = deferred.json()
    assert deferred_body["plan_revision"] == plan_body["plan_revision"] + 1
    updated = next(item for item in deferred_body["nodes"] if item["question_id"] == node["question_id"])
    assert updated["status"] == "DEFERRED"

    stale = api_client.patch(
        f"{BASE}/sessions/{session_id}/question-plan",
        headers=business_headers,
        json={
            "expected_question_plan_revision": plan_body["plan_revision"],
            "action": "REOPEN",
            "question_ids": [node["question_id"]],
            "reason": "契约测试过期版本",
        },
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"

    session = api_client.get(f"{BASE}/sessions/{session_id}", headers=business_headers)
    assert session.status_code == 200
    session_body = session.json()

    paused = api_client.post(
        f"{BASE}/sessions/{session_id}/controls",
        headers=business_headers,
        json={"command": "PAUSE", "expected_session_revision": session_body["revision"]},
    )
    assert paused.status_code == 200, paused.text
    paused_body = paused.json()
    assert paused_body["status"] == "PAUSED"

    resumed = api_client.post(
        f"{BASE}/sessions/{session_id}/controls",
        headers=business_headers,
        json={"command": "RESUME", "expected_session_revision": paused_body["revision"]},
    )
    assert resumed.status_code == 200, resumed.text
    resumed_body = resumed.json()
    assert resumed_body["status"] == "COLLECTING"

    closed = api_client.post(
        f"{BASE}/sessions/{session_id}/controls",
        headers=business_headers,
        json={"command": "CLOSE", "expected_session_revision": resumed_body["revision"]},
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "CLOSED"
