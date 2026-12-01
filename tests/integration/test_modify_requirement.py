"""Integration: chat modification appends a new version to the target requirement.

Quickstart V2 / technical solution 13.2: "从 2 个改成 3 个" must validate the
target and create ``RequirementVersion`` 2 (old value 2 -> new value 3), not a
second requirement.  The proposal may name the target with ``display_no``; when
it does not, the service may still resolve a unique active requirement in the
same dimension that carries one of the modified field codes.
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
from roster_agent.infrastructure.db.session_factory import (
    get_session_factory,
    session_scope,
)
from roster_agent.infrastructure.llm.providers.mock import MockProvider, build_proposal

pytestmark = pytest.mark.integration

INITIAL = "普通病区夜班至少 2 个护士。"
MODIFY = "普通病区夜班从 2 个改成 3 个。"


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


def _create_session_and_first_requirement(
    settings, principal
) -> tuple[uuid.UUID, uuid.UUID, str]:
    with session_scope(principal.tenant_id) as db:
        services = build_services(
            db, settings=settings, dispatcher=NullDispatcher(), llm_provider=MockProvider()
        )
        created = services.session_service.create(
            principal,
            title=f"修改需求 {uuid.uuid4().hex[:8]}",
            template_code="hospital_roster_general",
            scenario_type=ScenarioType.NEW_SYSTEM,
            declared_business_role="WARD_NURSE_MANAGER",
            scope={"org_unit_labels": ["普通病区"]},
            idempotency_key=str(uuid.uuid4()),
        )
        session_id = uuid.UUID(created.session_id)
        accepted, _ = services.message_service.send(
            principal, session_id, content=INITIAL, idempotency_key=str(uuid.uuid4())
        )

    with session_scope(principal.tenant_id) as db:
        services = build_services(
            db,
            settings=settings,
            dispatcher=NullDispatcher(),
            llm_provider=MockProvider(),
            with_orchestrator=True,
        )
        handle = services.lease_service.acquire(principal.tenant_id, session_id, ttl_seconds=60)
        assert handle is not None
        assert services.orchestrator is not None
        outcome = services.orchestrator.process_message(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            message_id=uuid.UUID(accepted.message_id),
            handle=handle,
        )
        assert outcome.status.value == "COMPLETED"
        services.lease_service.release(handle)

    with session_scope(principal.tenant_id) as db:
        services = build_services(db, settings=settings, dispatcher=NullDispatcher())
        requirements = services.requirements.list_for_session(principal.tenant_id, session_id)
        assert len(requirements) == 1
        requirement = requirements[0]
        return session_id, requirement.id, requirement.display_no


def _send_and_process_modify(settings, principal, session_id, provider: MockProvider) -> None:
    with session_scope(principal.tenant_id) as db:
        services = build_services(db, settings=settings, dispatcher=NullDispatcher())
        accepted, _ = services.message_service.send(
            principal, session_id, content=MODIFY, idempotency_key=str(uuid.uuid4())
        )
        modify_message_id = uuid.UUID(accepted.message_id)

    with session_scope(principal.tenant_id) as db:
        services = build_services(
            db,
            settings=settings,
            dispatcher=NullDispatcher(),
            llm_provider=provider,
            with_orchestrator=True,
        )
        handle = services.lease_service.acquire(principal.tenant_id, session_id, ttl_seconds=60)
        assert handle is not None
        assert services.orchestrator is not None
        outcome = services.orchestrator.process_message(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            message_id=modify_message_id,
            handle=handle,
        )
        assert outcome.status.value == "COMPLETED"
        services.lease_service.release(handle)


def _assert_single_requirement_updated_to_v2(
    settings, principal, session_id, requirement_id
) -> None:
    with session_scope(principal.tenant_id) as db:
        services = build_services(db, settings=settings, dispatcher=NullDispatcher())
        requirements = services.requirements.list_for_session(principal.tenant_id, session_id)
        assert len(requirements) == 1, "a chat modification must not create a second requirement"
        requirement = requirements[0]
        assert requirement.id == requirement_id
        assert requirement.current_version == 2
        assert requirement.status != "CONFLICT"
        versions = services.requirements.versions(principal.tenant_id, requirement.id)
        assert [version.version_no for version in versions] == [2, 1]

        old_values = services.requirements.field_values(principal.tenant_id, requirement.id, 1)
        new_values = services.requirements.field_values(principal.tenant_id, requirement.id, 2)
        old_minimum = [row for row in old_values if row.field_code == "minimum_staff"]
        new_minimum = [row for row in new_values if row.field_code == "minimum_staff"]
        assert [row.normalized_value_json for row in old_minimum] == [2]
        assert [row.normalized_value_json for row in new_minimum] == [3]
        evidences = services.evidences.list_for_requirement(principal.tenant_id, requirement.id)
        assert any(
            evidence.requirement_version_no == 2 and evidence.evidence_type == "USER_MESSAGE"
            for evidence in evidences
        )


def test_modify_with_explicit_reference_appends_version(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, requirement_id, display_no = _create_session_and_first_requirement(
        settings, principal
    )
    payload = build_proposal(MODIFY)
    payload["requirement_references"] = [
        {"display_no": display_no, "reference_reason": "用户在修改既有夜班人数"}
    ]
    _send_and_process_modify(
        settings, principal, session_id, MockProvider(canned={MODIFY: payload})
    )
    _assert_single_requirement_updated_to_v2(settings, principal, session_id, requirement_id)


def test_modify_without_references_resolves_unique_target(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id, requirement_id, _display_no = _create_session_and_first_requirement(
        settings, principal
    )
    payload = build_proposal(MODIFY)
    payload["requirement_references"] = []
    _send_and_process_modify(
        settings, principal, session_id, MockProvider(canned={MODIFY: payload})
    )
    _assert_single_requirement_updated_to_v2(settings, principal, session_id, requirement_id)
