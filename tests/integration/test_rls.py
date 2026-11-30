"""Integration: RLS isolation, reference-table privileges and composite FKs."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db import models  # noqa: F401 - registers tables
from roster_agent.infrastructure.db.base import Base

pytestmark = pytest.mark.integration

GLOBAL_TABLES = {"tenants", "users", "role_definitions", "question_template_versions"}


@pytest.fixture(scope="module")
def settings():
    return get_settings()


def _engine(url: str):
    engine = create_engine(url, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        engine.dispose()
        pytest.skip(f"integration DB unavailable: {exc}")
    return engine


@pytest.fixture(scope="module")
def migrator_engine(settings):
    engine = _engine(settings.migration_database_url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def runtime_engine(settings):
    engine = _engine(settings.database_url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def tenant_and_session(migrator_engine):
    with migrator_engine.connect() as conn:
        tenant_id = conn.execute(text("SELECT id FROM tenants ORDER BY code LIMIT 1")).scalar_one_or_none()
        if tenant_id is None:
            pytest.skip("seed data required: no tenant found")
        session_row = conn.execute(
            text("SELECT id FROM sessions WHERE tenant_id = :tenant_id LIMIT 1"),
            {"tenant_id": tenant_id},
        ).first()
    return tenant_id, (session_row[0] if session_row else None)


def _set_tenant(conn, tenant_id) -> None:
    # Transaction-scoped: the connection cannot leak a tenant into the next test.
    conn.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


def _rls_flags(conn) -> dict[str, tuple[bool, bool]]:
    rows = conn.execute(
        text(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public'"
        )
    ).all()
    return {row[0]: (row[1], row[2]) for row in rows}


def test_tenant_owned_tables_force_rls(migrator_engine) -> None:
    tenant_tables = [
        table.name
        for table in Base.metadata.sorted_tables
        if table.name not in GLOBAL_TABLES and "tenant_id" in table.columns
    ]
    assert tenant_tables, "metadata should contain tenant-owned tables"
    with migrator_engine.connect() as conn:
        flags = _rls_flags(conn)
    missing = [name for name in tenant_tables if flags.get(name) != (True, True)]
    assert not missing, f"tables without ENABLE/FORCE RLS: {sorted(missing)}"


def test_global_reference_tables_have_no_rls(migrator_engine) -> None:
    with migrator_engine.connect() as conn:
        flags = _rls_flags(conn)
    wrong = [name for name in GLOBAL_TABLES if flags.get(name) != (False, False)]
    assert not wrong, f"global tables unexpectedly have RLS: {sorted(wrong)}"


def test_without_tenant_context_nothing_is_visible(runtime_engine) -> None:
    with runtime_engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM sessions")).scalar_one()
    assert count == 0, "RLS must fail closed when app.tenant_id is unset"


def test_tenant_context_sees_own_rows(runtime_engine, tenant_and_session) -> None:
    tenant_id, _ = tenant_and_session
    with runtime_engine.connect() as conn:
        _set_tenant(conn, tenant_id)
        count = conn.execute(
            text("SELECT count(*) FROM sessions WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()
    assert count >= 1, "seeded tenant should see its own sessions"


def test_random_tenant_sees_nothing(runtime_engine) -> None:
    with runtime_engine.connect() as conn:
        _set_tenant(conn, uuid.uuid4())
        count = conn.execute(text("SELECT count(*) FROM sessions")).scalar_one()
    assert count == 0


def test_rls_blocks_cross_tenant_insert(runtime_engine, tenant_and_session) -> None:
    tenant_id, _ = tenant_and_session
    with runtime_engine.begin() as conn:
        _set_tenant(conn, tenant_id)
        with pytest.raises(ProgrammingError):
            conn.execute(
                text(
                    "INSERT INTO audit_events "
                    "(id, tenant_id, action, resource_type, result_status) "
                    "VALUES (:id, :tenant_id, 'rls.test', 'TEST', 'SUCCESS')"
                ),
                {"id": uuid.uuid4(), "tenant_id": uuid.uuid4()},
            )


def test_reference_tables_are_read_only_for_runtime(runtime_engine) -> None:
    with runtime_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM tenants")).scalar_one() >= 1
        with pytest.raises(ProgrammingError):
            conn.execute(text("UPDATE tenants SET name = name WHERE false"))


def test_composite_fk_blocks_cross_tenant_message(migrator_engine, tenant_and_session) -> None:
    _, session_id = tenant_and_session
    if session_id is None:
        pytest.skip("seed data required: no session found")
    with migrator_engine.begin() as conn, pytest.raises(IntegrityError) as excinfo:
        conn.execute(
            text(
                "INSERT INTO messages "
                "(id, tenant_id, session_id, input_seq, message_order, "
                " sender_type, content_redacted, content_status, processing_status, accepted_at) "
                "VALUES (:id, :tenant_id, :session_id, NULL, :message_order, "
                " 'USER', 'x', 'SAFE', 'QUEUED', now())"
            ),
            {
                "id": uuid.uuid4(),
                "tenant_id": uuid.uuid4(),
                "session_id": session_id,
                "message_order": 999_999,
            },
        )
    assert "fk_messages_session_tenant" in str(excinfo.value)
