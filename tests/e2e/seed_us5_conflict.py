"""Seed a session with one OPEN conflict for the US5 Playwright spec."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import text

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import ScenarioType
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.models.conflict import Conflict, ConflictRequirement
from roster_agent.infrastructure.db.models.requirement import RequirementStatusHistory
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory, session_scope
from roster_agent.infrastructure.llm.providers.mock import MockProvider


def main() -> None:
    settings = get_settings()
    db = get_session_factory()()
    try:
        auth = AuthService(settings, ReferenceRepository(db))
        token, _ = auth.login_local("wang.nurse", "Pilot-Ward-2026!")
        identity = auth.identity_from_token(token)
        db.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(identity.tenant_id)},
        )
        principal = auth.principal_for(identity)
        db.commit()
    finally:
        db.close()

    with session_scope(principal.tenant_id) as session_db:
        services = build_services(
            session_db,
            settings=settings,
            dispatcher=NullDispatcher(),
            llm_provider=MockProvider(),
            with_orchestrator=True,
        )
        created = services.session_service.create(
            principal,
            title=f"E2E US5 冲突 {uuid.uuid4().hex[:6]}",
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
            content="普通病区夜班至少 3 个护士；连续夜班不超过 3 天，休息至少 11 小时。",
            idempotency_key=str(uuid.uuid4()),
        )
        handle = services.lease_service.acquire(principal.tenant_id, session_id, ttl_seconds=60)
        assert handle is not None, "could not acquire the session lease"
        assert services.orchestrator is not None, "orchestrator was not built"
        services.orchestrator.process_message(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            message_id=uuid.UUID(accepted.message_id),
            handle=handle,
        )

    with session_scope(principal.tenant_id) as session_db:
        services = build_services(session_db, settings=settings)
        rows = services.requirements.list_for_session(principal.tenant_id, session_id)
        assert len(rows) >= 2, "seeded session needs at least two requirements"
        first, second = rows[0], rows[1]
        for row in (first, second):
            row.status = "CONFLICT"
        conflict = Conflict(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            conflict_type="VALUE_CONFLICT",
            rule_code="R1_VALUE_CONFLICT_HARD",
            impact_level="HIGH",
            description="E2E 冲突：夜班最低人数不一致",
            detector_type="DETERMINISTIC",
            status="OPEN",
            resolution_question="请确认以哪一条为准。",
        )
        session_db.add(conflict)
        session_db.flush()
        for row in (first, second):
            session_db.add(
                ConflictRequirement(
                    tenant_id=principal.tenant_id,
                    conflict_id=conflict.id,
                    requirement_id=row.id,
                    requirement_version_no=row.current_version,
                    status_before_conflict="TO_CONFIRM",
                )
            )
            session_db.add(
                RequirementStatusHistory(
                    tenant_id=principal.tenant_id,
                    requirement_id=row.id,
                    version_no=row.current_version,
                    from_status="TO_CONFIRM",
                    to_status="CONFLICT",
                    reason_code="CONFLICT_DETECTED",
                    actor_type="SYSTEM",
                )
            )
        session_db.flush()
        print(json.dumps({"session_id": str(session_id), "conflict_id": str(conflict.id)}))


if __name__ == "__main__":
    main()
