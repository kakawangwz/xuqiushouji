"""Contract: dev login routes do not exist outside local/test."""

from __future__ import annotations

import pytest
from apps.api.main import create_app
from fastapi.testclient import TestClient

from roster_agent.config.settings import Settings

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def test_dev_auth_routes_are_absent_in_production(monkeypatch) -> None:
    settings = Settings(
        app_env="production",
        auth_mode="local",
        local_auth_secret="x" * 40,
        dev_auto_login_default_subject="wang.nurse",
    )
    monkeypatch.setattr("apps.api.main.get_settings", lambda: settings)

    with TestClient(create_app()) as client:
        assert client.get(f"{BASE}/auth/dev-users").status_code == 404
        assert client.post(f"{BASE}/auth/dev-login", json={}).status_code == 404
        paths = client.get("/openapi.json").json()["paths"]
        assert not any("dev-login" in path or "dev-users" in path for path in paths)
