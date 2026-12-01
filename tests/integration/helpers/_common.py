"""Shared helpers for integration tests (real PostgreSQL + Mock LLM)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from roster_agent.application.container import Services, build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.application.services.agent_orchestrator import ProcessOutcome
from roster_agent.config.settings import Settings, get_settings
from roster_agent.domain.enums import ScenarioType
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import (
    get_session_factory,
    session_scope,
)
from roster_agent.infrastructure.llm.providers.mock import MockProvider

BUSINESS_SUBJECT = "wang.nurse"
BUSINESS_PASSWORD = "Pilot-Ward-2026!"


def load_principal() -> tuple[Settings, Principal]:
    settings = get_settings()
    db = get_session_factory()()
    try:
        auth = AuthService(settings, ReferenceRepository(db))
        try:
            token, _ = auth.login_local(BUSINESS_SUBJECT, BUSINESS_PASSWORD)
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


def services(
    db,
    settings: Settings,
    *,
    provider: MockProvider | None = None,
    with_orchestrator: bool = False,
) -> Services:
    return build_services(
        db,
        settings=settings,
        dispatcher=NullDispatcher(),
        llm_provider=provider or MockProvider(),
        with_orchestrator=with_orchestrator,
    )


def create_session(
    settings: Settings,
    principal: Principal,
    *,
    scenario: ScenarioType = ScenarioType.NEW_SYSTEM,
    scope: dict | None = None,
    title: str | None = None,
) -> uuid.UUID:
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        created = svc.session_service.create(
            principal,
            title=title or f"integration-{uuid.uuid4().hex[:8]}",
            template_code="hospital_roster_general",
            scenario_type=scenario,
            declared_business_role="WARD_NURSE_MANAGER",
            scope=scope if scope is not None else {"org_unit_labels": ["普通病区"]},
            idempotency_key=str(uuid.uuid4()),
        )
        return uuid.UUID(created.session_id)


def send_message(settings: Settings, principal: Principal, session_id: uuid.UUID, content: str) -> uuid.UUID:
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        accepted, _ = svc.message_service.send(
            principal, session_id, content=content, idempotency_key=str(uuid.uuid4())
        )
        return uuid.UUID(accepted.message_id)


def process_message(
    settings: Settings,
    principal: Principal,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    *,
    provider: MockProvider | None = None,
) -> ProcessOutcome:
    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings, provider=provider, with_orchestrator=True)
        handle = svc.lease_service.acquire(principal.tenant_id, session_id, ttl_seconds=60)
        if handle is None:
            raise RuntimeError("session lease is busy")
        try:
            if svc.orchestrator is None:
                raise RuntimeError("orchestrator was not built")
            return svc.orchestrator.process_message(
                tenant_id=principal.tenant_id,
                session_id=session_id,
                message_id=message_id,
                handle=handle,
            )
        finally:
            svc.lease_service.release(handle)
