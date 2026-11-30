"""Integration: lease expiry and fencing reject a stale worker's commit.

Simulates the quickstart V8 failure without killing a process: acquire a lease,
expire it in the database, let another worker steal it (higher fencing token),
then prove the old token can neither hold the lease nor commit message results.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import ScenarioType
from roster_agent.domain.errors import SequenceBlocked
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory, session_scope
from roster_agent.infrastructure.llm.providers.mock import MockProvider

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def principal_bundle():
    settings = get_settings()
    db = get_session_factory()()
    try:
        auth = AuthService(settings, ReferenceRepository(db))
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


def _services(db, settings, *, with_orchestrator: bool = False):
    return build_services(
        db,
        settings=settings,
        dispatcher=NullDispatcher(),
        llm_provider=MockProvider(),
        with_orchestrator=with_orchestrator,
    )


def _expire_lease(tenant_id: uuid.UUID, session_id: uuid.UUID) -> None:
    with session_scope(tenant_id) as db:
        db.execute(
            text(
                "UPDATE session_processing_leases "
                "SET lease_until = now() - interval '1 minute' "
                "WHERE tenant_id = :tenant_id AND session_id = :session_id"
            ),
            {"tenant_id": tenant_id, "session_id": session_id},
        )


def test_stale_fencing_token_is_rejected_and_rolls_back(principal_bundle) -> None:
    settings, principal = principal_bundle
    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        created = services.session_service.create(
            principal,
            title=f"fencing-{uuid.uuid4().hex[:8]}",
            template_code="hospital_roster_general",
            scenario_type=ScenarioType.NEW_SYSTEM,
            declared_business_role=None,
            scope={},
            idempotency_key=str(uuid.uuid4()),
        )
        session_id = uuid.UUID(created.session_id)
        accepted, _ = services.message_service.send(
            principal,
            session_id,
            content="普通病区夜班至少 3 个护士。",
            idempotency_key=str(uuid.uuid4()),
        )

    with session_scope(principal.tenant_id) as db:
        first = _services(db, settings).lease_service.acquire(principal.tenant_id, session_id, ttl_seconds=60)
        assert first is not None, "first lease should be acquired"

    _expire_lease(principal.tenant_id, session_id)

    with session_scope(principal.tenant_id) as db:
        second = _services(db, settings).lease_service.acquire(
            principal.tenant_id, session_id, ttl_seconds=60
        )
        assert second is not None, "an expired lease must be stealable"
        assert second.fencing_token == first.fencing_token + 1

    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        with pytest.raises(SequenceBlocked):
            services.lease_service.ensure_still_held(first)
        services.lease_service.ensure_still_held(second)

    with pytest.raises(SequenceBlocked), session_scope(principal.tenant_id) as db:
        services = _services(db, settings, with_orchestrator=True)
        assert services.orchestrator is not None
        services.orchestrator.process_message(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            message_id=uuid.UUID(accepted.message_id),
            handle=first,
        )

    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        session = services.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.next_process_input_seq == 1, "stale worker must not advance the sequence"
        assert services.requirements.list_for_session(principal.tenant_id, session_id) == []
