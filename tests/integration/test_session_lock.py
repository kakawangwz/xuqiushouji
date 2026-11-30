"""Integration: locking a session must refresh stale identity-map state.

Regression for the duplicate ``message_order`` failure observed when the API and
worker allocated sequence counters concurrently: ``SELECT ... FOR UPDATE``
returned an object already present in the identity map without refreshing it.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import ScenarioType
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory, session_scope
from roster_agent.infrastructure.llm.providers.mock import MockProvider

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    settings = get_settings()
    db = get_session_factory()()
    try:
        references = ReferenceRepository(db)
        auth = AuthService(settings, references)
        try:
            token, _ = auth.login_local("wang.nurse", "Pilot-Ward-2026!")
        except Exception as exc:
            pytest.skip(f"integration DB/seed unavailable: {exc}")
        identity = auth.identity_from_token(token)
        db.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(identity.tenant_id)},
        )
        principal = auth.principal_for(identity)
        db.commit()
    finally:
        db.close()
    return settings, principal


def test_lock_refreshes_stale_session_counters(principal_bundle) -> None:
    settings, principal = principal_bundle
    with session_scope(principal.tenant_id) as db:
        services = build_services(
            db,
            settings=settings,
            dispatcher=NullDispatcher(),
            llm_provider=MockProvider(),
        )
        created = services.session_service.create(
            principal,
            title=f"锁刷新测试 {uuid.uuid4().hex[:8]}",
            template_code="hospital_roster_general",
            scenario_type=ScenarioType.NEW_SYSTEM,
            declared_business_role=None,
            scope={},
            idempotency_key=str(uuid.uuid4()),
        )
        session_id = uuid.UUID(created.session_id)

    stale = get_session_factory()()
    try:
        stale.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(principal.tenant_id)},
        )
        repository = SessionRepository(stale)
        loaded = repository.get(principal.tenant_id, session_id)
        assert loaded is not None, "session should exist"
        original_order = loaded.next_message_order

        with session_scope(principal.tenant_id) as other:
            other_repository = SessionRepository(other)
            locked = other_repository.lock_or_raise(principal.tenant_id, session_id)
            locked.next_message_order = original_order + 5
            other.flush()

        refreshed = repository.lock_or_raise(principal.tenant_id, session_id)
        assert refreshed is loaded, "the same identity-map instance is returned"
        assert refreshed.next_message_order == original_order + 5, (
            "SELECT FOR UPDATE must refresh stale counters; otherwise the API and "
            "worker can allocate the same message_order"
        )
        stale.rollback()
    finally:
        stale.close()
