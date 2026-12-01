"""Contract: analysis read/history and feedback (US3)."""

from __future__ import annotations

import uuid

import pytest

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def test_analysis_read_history_and_feedback(
    api_client, business_headers: dict[str, str], requirement_factory
) -> None:
    fixture = requirement_factory()
    message_id = str(fixture["message_id"])
    analysis_id = str(fixture["analysis_id"])

    response = api_client.get(
        f"{BASE}/messages/{message_id}/analysis", headers=business_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["message_id"] == message_id
    current = body["current"]
    assert current is not None
    assert current["analysis_id"] == analysis_id
    assert current["primary_intent"]
    assert current["dimensions"]
    assert current["fields"]
    assert current["next_action"]
    assert body["history"], "history must include the current attempt"

    feedback = api_client.post(
        f"{BASE}/analyses/{analysis_id}/feedback",
        headers=business_headers,
        json={"feedback_type": "MARKED_CORRECT", "comment": "契约测试反馈"},
    )
    assert feedback.status_code == 201, feedback.text
    payload = feedback.json()
    assert payload["analysis_id"] == analysis_id
    assert payload["feedback_type"] == "MARKED_CORRECT"
    assert uuid.UUID(payload["feedback_id"])

    missing = api_client.get(
        f"{BASE}/messages/{uuid.uuid4()}/analysis", headers=business_headers
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "RESOURCE_NOT_FOUND"
