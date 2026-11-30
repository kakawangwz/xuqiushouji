"""Shared pytest configuration.

Unit tests are pure and need no database.  Integration/contract tests are marked
and require `DATABASE_URL`/`REDIS_URL` pointing at real services (see CI).
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("AUTH_MODE", "local")
os.environ.setdefault("LOCAL_AUTH_SECRET", "test-only-secret-value-32-bytes-minimum")
os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("DLP_ENFORCEMENT", "block")


@pytest.fixture(scope="session")
def settings():
    from roster_agent.config.settings import get_settings

    return get_settings()
