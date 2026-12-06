"""Contract: read-only intent inspection endpoint."""

from __future__ import annotations

import uuid

import pytest

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def test_analysis_read_returns_current_and_fields(
    api_client, business_headers: dict[str, str], requirement_factory
) -> None:
    fixture = requirement_factory()
    message_id = str(fixture["message_id"])

    response = api_client.get(f"{BASE}/messages/{message_id}/analysis", headers=business_headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["message_id"] == message_id
    current = body["current"]
    assert current is not None
    assert current["analysis_id"] == str(fixture["analysis_id"])
    assert current["primary_intent"]
    assert current["dimensions"]
    assert current["fields"]
    field = current["fields"][0]
    assert field["field_code"]
    assert field["display_value"] is not None
    assert field["confidence_level"]
    assert field["field_status"]
    assert field["source_start_utf16"] >= 0
    assert body["history"], "history must include the current attempt"


def test_unknown_message_is_not_found(api_client, business_headers: dict[str, str]) -> None:
    response = api_client.get(f"{BASE}/messages/{uuid.uuid4()}/analysis", headers=business_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"


def test_platform_admin_cannot_read_business_analysis(
    api_client, platform_one_headers: dict[str, str], requirement_factory
) -> None:
    fixture = requirement_factory()
    message_id = str(fixture["message_id"])

    response = api_client.get(f"{BASE}/messages/{message_id}/analysis", headers=platform_one_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"
