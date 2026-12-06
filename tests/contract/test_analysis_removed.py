"""Contract: the read-only analysis panel exists; correction/feedback writes do not."""

from __future__ import annotations

import uuid

import pytest

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def test_unknown_message_analysis_is_not_found(api_client, business_headers: dict[str, str]) -> None:
    message_id = uuid.uuid4()
    analysis_id = uuid.uuid4()
    assert (
        api_client.get(f"{BASE}/messages/{message_id}/analysis", headers=business_headers).status_code == 404
    )
    assert (
        api_client.post(
            f"{BASE}/analyses/{analysis_id}/corrections",
            headers=business_headers,
            json={"extracted_field_id": str(uuid.uuid4()), "new_value": 1},
        ).status_code
        == 404
    )
    assert (
        api_client.post(
            f"{BASE}/analyses/{analysis_id}/feedback",
            headers=business_headers,
            json={"feedback_type": "MARKED_CORRECT"},
        ).status_code
        == 404
    )


def test_openapi_exposes_only_the_read_analysis_endpoint(api_client) -> None:
    paths = api_client.get("/openapi.json").json()["paths"]
    assert any(path.endswith("/analysis") for path in paths)
    assert not any("/analyses/" in path for path in paths)
