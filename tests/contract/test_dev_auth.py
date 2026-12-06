"""Contract: local-only passwordless dev login."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import text

from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db.session_factory import get_session_factory

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def test_dev_login_with_default_subject_and_cookie(api_client) -> None:
    response = api_client.post(f"{BASE}/auth/dev-login", json={})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["subject"] == "wang.nurse"
    assert body["display_name"]
    assert body["access_token"]
    assert body["expires_in"] > 0
    cookie = response.cookies.get("roster_session")
    assert cookie == body["access_token"]
    assert "httponly" in response.headers["set-cookie"].lower()

    me = api_client.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200, me.text
    assert me.json()["display_name"] == body["display_name"]


def test_dev_login_allows_a_listed_subject(api_client) -> None:
    response = api_client.post(f"{BASE}/auth/dev-login", json={"subject": "zhao.policy"})
    assert response.status_code == 200, response.text
    assert response.json()["subject"] == "zhao.policy"


def test_dev_login_rejects_subject_outside_allowlist(api_client) -> None:
    response = api_client.post(f"{BASE}/auth/dev-login", json={"subject": "root"})
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_dev_login_audit_has_no_token_or_password(api_client) -> None:
    response = api_client.post(f"{BASE}/auth/dev-login", json={"subject": "wang.nurse"})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    me = api_client.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {token}"})
    tenant_id = me.json()["tenant_id"]

    db = get_session_factory()()
    try:
        db.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": tenant_id},
        )
        row = (
            db.execute(
                text(
                    "SELECT after_json_redacted, source_ip, request_id FROM audit_events "
                    "WHERE tenant_id = :tenant_id AND action = 'auth.dev_login' "
                    "ORDER BY created_at DESC LIMIT 1"
                ),
                {"tenant_id": tenant_id},
            )
            .mappings()
            .one()
        )
    finally:
        db.close()
    serialized = json.dumps(row["after_json_redacted"], ensure_ascii=False)
    assert "wang.nurse" in serialized
    assert token not in serialized
    assert "password" not in serialized.lower()
    assert row["source_ip"]
    assert row["request_id"]


def test_dev_login_rejects_allowlisted_unknown_user(api_client, monkeypatch) -> None:
    from apps.api.routers import dev_auth

    settings = get_settings().model_copy(
        update={"dev_auto_login_subjects": [*get_settings().dev_auto_login_subjects, "missing.user"]}
    )
    monkeypatch.setattr(dev_auth, "get_settings", lambda: settings)

    response = api_client.post(f"{BASE}/auth/dev-login", json={"subject": "missing.user"})
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"


def test_dev_users_returns_only_allowlisted_resolvable_accounts(api_client) -> None:
    response = api_client.get(f"{BASE}/auth/dev-users")
    assert response.status_code == 200, response.text
    users = response.json()
    subjects = {item["subject"] for item in users}
    assert "wang.nurse" in subjects
    assert "zhao.policy" in subjects
    assert all(item["display_name"] for item in users)
