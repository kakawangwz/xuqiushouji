"""Integration: Alembic head and ORM metadata conformance."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db import models  # noqa: F401 - registers tables
from roster_agent.infrastructure.db.base import Base

pytestmark = pytest.mark.integration

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"

CORE_TABLES = {
    "tenants",
    "users",
    "tenant_memberships",
    "membership_role_assignments",
    "membership_scopes",
    "sessions",
    "messages",
    "message_analyses",
    "extracted_fields",
    "requirements",
    "requirement_versions",
    "requirement_field_values",
    "evidences",
    "conflicts",
    "conflict_requirements",
    "report_requests",
    "report_snapshots",
    "audit_events",
    "deletion_requests",
    "llm_calls",
}


@pytest.fixture(scope="module")
def engine():
    settings = get_settings()
    engine = create_engine(settings.migration_database_url, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        engine.dispose()
        pytest.skip(f"integration DB unavailable: {exc}")
    yield engine
    engine.dispose()


def test_database_matches_orm_metadata(engine) -> None:
    with engine.connect() as conn:
        context = MigrationContext.configure(conn)
        differences = compare_metadata(context, Base.metadata)
    assert differences == [], f"schema drift between models and migrations: {differences}"


def test_alembic_database_is_at_head(engine) -> None:
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    assert head is not None, "no Alembic head found"
    with engine.connect() as conn:
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert current == head, f"database at {current}, head is {head}"


def test_core_tables_exist(engine) -> None:
    with engine.connect() as conn:
        tables = set(
            conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars()
        )
    missing = CORE_TABLES - tables
    assert not missing, f"missing core tables: {sorted(missing)}"
