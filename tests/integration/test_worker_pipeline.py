"""Integration: real PostgreSQL + Mock LLM, full worker pipeline.

Requires the compose database and the demo seed (``quickstart.md``).  Skips when
the database or seed is unavailable, so it can run in CI after migrations+seed.

Covered: session creation, message intake, drain orchestration, requirement
versions + evidence, llm_calls metadata, report snapshot, and RLS isolation.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import ReportType, ScenarioType
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import (
    get_session_factory,
    read_scope,
    session_scope,
)
from roster_agent.infrastructure.llm.providers.mock import MockProvider

pytestmark = pytest.mark.integration

MESSAGE = "普通病区夜班至少 3 个护士；连续夜班不超过 3 天，休息至少 11 小时。"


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


def _services(db, settings, *, with_orchestrator: bool = False):
    return build_services(
        db,
        settings=settings,
        dispatcher=NullDispatcher(),
        llm_provider=MockProvider(),
        with_orchestrator=with_orchestrator,
    )


def test_message_pipeline_creates_traceable_requirements_and_report(principal_bundle) -> None:
    settings, principal = principal_bundle
    dispatcher = NullDispatcher()

    with session_scope(principal.tenant_id) as db:
        services = build_services(db, settings=settings, dispatcher=dispatcher, llm_provider=MockProvider())
        created = services.session_service.create(
            principal,
            title=f"集成测试 {uuid.uuid4().hex[:8]}",
            template_code="hospital_roster_general",
            scenario_type=ScenarioType.NEW_SYSTEM,
            declared_business_role="WARD_NURSE_MANAGER",
            scope={"org_unit_labels": ["普通病区"]},
            idempotency_key=str(uuid.uuid4()),
        )
        session_id = uuid.UUID(created.session_id)
        accepted, was_created = services.message_service.send(
            principal,
            session_id,
            content=MESSAGE,
            idempotency_key=str(uuid.uuid4()),
        )
        assert was_created is True
        message_id = uuid.UUID(accepted.message_id)

    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings, with_orchestrator=True)
        handle = services.lease_service.acquire(principal.tenant_id, session_id, ttl_seconds=60)
        assert handle is not None
        assert services.orchestrator is not None
        outcome = services.orchestrator.process_message(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            message_id=message_id,
            handle=handle,
        )
        assert outcome.status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        requirements = services.requirements.list_for_session(principal.tenant_id, session_id)
        assert requirements, "worker should have captured at least one requirement"
        evidences = services.evidences.list_for_requirement(principal.tenant_id, requirements[0].id)
        assert evidences, "every captured requirement needs locatable evidence"
        assert all(item.evidence_type in {"USER_MESSAGE", "AI_SUGGESTION"} for item in evidences)
        analysis = services.analyses.latest_for_message(principal.tenant_id, message_id)
        assert analysis is not None and analysis.analysis_status == "SUCCEEDED"
        message = services.messages.get(principal.tenant_id, message_id)
        assert message is not None and message.processing_status == "COMPLETED"
        llm_calls = db.execute(
            text("SELECT count(*) FROM llm_calls WHERE tenant_id = :tenant_id AND status = 'SUCCESS'"),
            {"tenant_id": str(principal.tenant_id)},
        ).scalar_one()
        assert llm_calls >= 1

    with read_scope(principal.tenant_id, isolation="REPEATABLE READ") as db:
        services = _services(db, settings)
        request = services.report_service.request(
            principal,
            session_id,
            report_type=ReportType.STAGE,
            requested_after_input_seq=None,
            idempotency_key=str(uuid.uuid4()),
        )
        snapshot = services.report_service.generate(principal.tenant_id, uuid.UUID(request.report_request_id))
        db.commit()
    assert snapshot.report_version == 1
    assert snapshot.snapshot_revision >= 1
    assert "报告" in snapshot.content_md

    # RLS: no tenant context -> nothing visible; correct tenant -> rows visible.
    with session_scope() as db:
        assert db.execute(text("SELECT count(*) FROM requirements")).scalar_one() == 0
    with session_scope(principal.tenant_id) as db:
        visible = db.execute(text("SELECT count(*) FROM requirements")).scalar_one()
        assert visible >= 1
