"""REST contract: auth, sessions, messages, idempotency, version conflicts.

Runs against the compose database and demo seed; skips when unavailable.
The worker is intentionally not required: contract assertions only depend on
synchronous API behaviour (202/409/400 envelopes), never on processing timing.
"""

from __future__ import annotations

import uuid

import pytest
from apps.api.main import app
from fastapi.testclient import TestClient

from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory

pytestmark = pytest.mark.contract

BASE = "/api/v1"
LOGIN = {"issuer": "local", "subject": "wang.nurse", "password": "Pilot-Ward-2026!"}


@pytest.fixture(scope="module")
def client():
    db = get_session_factory()()
    try:
        settings = get_settings()
        try:
            AuthService(settings, ReferenceRepository(db)).login_local(LOGIN["subject"], LOGIN["password"])
        except Exception as exc:
            pytest.skip(f"contract tests need compose DB + seed: {exc}")
    finally:
        db.close()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def auth_headers(client: TestClient) -> dict[str, str]:
    response = client.post(f"{BASE}/auth/login", json=LOGIN)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _latest_template_version() -> str:
    db = get_session_factory()()
    try:
        latest = ReferenceRepository(db).latest_template("hospital_roster_general")
        assert latest is not None, "hospital_roster_general must be seeded"
        return latest.version
    finally:
        db.close()


def _create_session(client: TestClient, headers: dict[str, str]) -> dict:
    response = client.post(
        f"{BASE}/sessions",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "title": f"契约测试 {uuid.uuid4().hex[:8]}",
            "template_code": "hospital_roster_general",
            "scenario_type": "NEW_SYSTEM",
            "scope": {"org_unit_labels": ["普通病区"]},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _send(client: TestClient, headers: dict[str, str], session_id: str, key: str | None = None):
    return client.post(
        f"{BASE}/sessions/{session_id}/messages",
        headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())},
        json={"content": "普通病区夜班至少 3 个护士。"},
    )


def test_auth_me_exposes_tenant_roles_and_scopes(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.get(f"{BASE}/auth/me", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["tenant_id"]
    assert "BUSINESS_USER" in body["roles"]
    assert body["scopes"]


def test_unauthenticated_returns_error_envelope() -> None:
    with TestClient(app) as anonymous:
        response = anonymous.get(f"{BASE}/sessions")
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "UNAUTHENTICATED"
    assert body["message"]


def test_create_session_is_idempotent(client: TestClient, auth_headers: dict[str, str]) -> None:
    key = str(uuid.uuid4())
    payload = {
        "title": "幂等会话",
        "template_code": "hospital_roster_general",
        "scenario_type": "NEW_SYSTEM",
        "scope": {"org_unit_labels": ["普通病区"]},
    }
    first = client.post(f"{BASE}/sessions", headers={**auth_headers, "Idempotency-Key": key}, json=payload)
    second = client.post(f"{BASE}/sessions", headers={**auth_headers, "Idempotency-Key": key}, json=payload)
    assert first.status_code == second.status_code == 201
    assert first.json()["session_id"] == second.json()["session_id"]
    assert first.json()["status"] == "INIT"
    assert first.json()["template_version"] == _latest_template_version()


def test_message_requires_idempotency_key(client: TestClient, auth_headers: dict[str, str]) -> None:
    session = _create_session(client, auth_headers)
    response = client.post(
        f"{BASE}/sessions/{session['session_id']}/messages",
        headers=auth_headers,
        json={"content": "普通病区夜班至少 3 个护士。"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_ARGUMENT"


def test_message_is_idempotent_and_input_seq_monotonic(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    session = _create_session(client, auth_headers)
    key = str(uuid.uuid4())
    first = _send(client, auth_headers, session["session_id"], key)
    assert first.status_code == 202, first.text
    duplicate = _send(client, auth_headers, session["session_id"], key)
    assert duplicate.status_code == 202
    assert duplicate.json()["message_id"] == first.json()["message_id"]

    second = _send(client, auth_headers, session["session_id"])
    assert second.status_code == 202
    assert second.json()["input_seq"] == first.json()["input_seq"] + 1


def test_stale_session_control_returns_version_conflict(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    session = _create_session(client, auth_headers)
    assert _send(client, auth_headers, session["session_id"]).status_code == 202
    response = client.post(
        f"{BASE}/sessions/{session['session_id']}/controls",
        headers=auth_headers,
        json={"command": "CLOSE", "expected_session_revision": session["revision"]},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "VERSION_CONFLICT"


def test_closed_session_rejects_messages(client: TestClient, auth_headers: dict[str, str]) -> None:
    session = _create_session(client, auth_headers)
    assert _send(client, auth_headers, session["session_id"]).status_code == 202
    current = client.get(f"{BASE}/sessions/{session['session_id']}", headers=auth_headers).json()
    closed = client.post(
        f"{BASE}/sessions/{session['session_id']}/controls",
        headers=auth_headers,
        json={"command": "CLOSE", "expected_session_revision": current["revision"]},
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "CLOSED"
    rejected = _send(client, auth_headers, session["session_id"])
    assert rejected.status_code == 409
    assert rejected.json()["code"] == "SESSION_CLOSED"


def test_unknown_session_returns_safe_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.get(f"{BASE}/sessions/{uuid.uuid4()}", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"
