"""Shared contract fixtures.

Contract tests assert HTTP behaviour, not queue transport.  The API dispatcher
is forced to a Null implementation for this directory so a developer's running
worker cannot race the in-process fixtures; worker/queue behaviour is covered by
the integration suite.  The requirement fixture processes a message in-process
with the Mock provider for the same determinism.
"""

from __future__ import annotations

import uuid

import pytest
from apps.api.main import app
from fastapi.testclient import TestClient
from sqlalchemy import text

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import ScenarioType
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory, session_scope
from roster_agent.infrastructure.llm.providers.mock import MockProvider

BASE = "/api/v1"
BUSINESS_LOGIN = {"issuer": "local", "subject": "wang.nurse", "password": "Pilot-Ward-2026!"}
POLICY_LOGIN = {"issuer": "local", "subject": "zhao.policy", "password": "Pilot-Policy-2026!"}
TENANT_ADMIN_LOGIN = {"issuer": "local", "subject": "admin.tenant", "password": "Pilot-Tenant-2026!"}
PLATFORM_ONE_LOGIN = {
    "issuer": "local",
    "subject": "admin.platform.one",
    "password": "Pilot-Platform-2026!",
}
PLATFORM_TWO_LOGIN = {
    "issuer": "local",
    "subject": "admin.platform.two",
    "password": "Pilot-Platform-2026!",
}
MESSAGE = "普通病区夜班至少 3 个护士；连续夜班不超过 3 天，休息至少 11 小时。"


@pytest.fixture(scope="module", autouse=True)
def _disable_background_dispatch():
    from apps.api import dependencies as api_dependencies

    original = api_dependencies._dispatcher
    api_dependencies._dispatcher = NullDispatcher()
    yield
    api_dependencies._dispatcher = original


@pytest.fixture(scope="module")
def api_client():
    db = get_session_factory()()
    try:
        settings = get_settings()
        try:
            AuthService(settings, ReferenceRepository(db)).login_local(
                str(BUSINESS_LOGIN["subject"]), str(BUSINESS_LOGIN["password"])
            )
        except Exception as exc:
            pytest.skip(f"contract tests need compose DB + seed: {exc}")
    finally:
        db.close()
    with TestClient(app) as client:
        yield client


def _login(client: TestClient, credentials: dict[str, str]) -> dict[str, str]:
    response = client.post(f"{BASE}/auth/login", json=credentials)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="module")
def business_headers(api_client: TestClient) -> dict[str, str]:
    return _login(api_client, BUSINESS_LOGIN)


@pytest.fixture(scope="module")
def policy_headers(api_client: TestClient) -> dict[str, str]:
    return _login(api_client, POLICY_LOGIN)


@pytest.fixture(scope="module")
def tenant_admin_headers(api_client: TestClient) -> dict[str, str]:
    return _login(api_client, TENANT_ADMIN_LOGIN)


@pytest.fixture(scope="module")
def platform_one_headers(api_client: TestClient) -> dict[str, str]:
    return _login(api_client, PLATFORM_ONE_LOGIN)


@pytest.fixture(scope="module")
def platform_two_headers(api_client: TestClient) -> dict[str, str]:
    return _login(api_client, PLATFORM_TWO_LOGIN)


@pytest.fixture(scope="module")
def principal_bundle():
    settings = get_settings()
    db = get_session_factory()()
    try:
        references = ReferenceRepository(db)
        auth = AuthService(settings, references)
        try:
            token, _ = auth.login_local(str(BUSINESS_LOGIN["subject"]), str(BUSINESS_LOGIN["password"]))
        except Exception as exc:
            pytest.skip(f"contract tests need compose DB + seed: {exc}")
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


@pytest.fixture
def requirement_factory(api_client: TestClient, business_headers: dict[str, str], principal_bundle):
    settings, principal = principal_bundle

    def make() -> dict[str, object]:
        session_response = api_client.post(
            f"{BASE}/sessions",
            headers={**business_headers, "Idempotency-Key": str(uuid.uuid4())},
            json={
                "title": f"契约夹具 {uuid.uuid4().hex[:8]}",
                "template_code": "hospital_roster_general",
                "scenario_type": ScenarioType.NEW_SYSTEM.value,
                "scope": {"org_unit_labels": ["普通病区"]},
            },
        )
        assert session_response.status_code == 201, session_response.text
        session_id = uuid.UUID(session_response.json()["session_id"])

        with session_scope(principal.tenant_id) as db:
            services = build_services(
                db,
                settings=settings,
                dispatcher=NullDispatcher(),
                llm_provider=MockProvider(),
                with_orchestrator=True,
            )
            accepted, _ = services.message_service.send(
                principal,
                session_id,
                content=MESSAGE,
                idempotency_key=str(uuid.uuid4()),
            )
            handle = services.lease_service.acquire(principal.tenant_id, session_id, ttl_seconds=60)
            assert handle is not None, "could not acquire the session lease"
            assert services.orchestrator is not None, "orchestrator was not built"
            outcome = services.orchestrator.process_message(
                tenant_id=principal.tenant_id,
                session_id=session_id,
                message_id=uuid.UUID(accepted.message_id),
                handle=handle,
            )
            assert outcome.status.value == "COMPLETED", outcome.status

        with session_scope(principal.tenant_id) as db:
            services = build_services(db, settings=settings)
            rows = services.requirements.list_for_session(principal.tenant_id, session_id)
            assert rows, "fixture expected the pipeline to capture a requirement"
            row = next(
                (item for item in rows if item.status == "TO_CONFIRM"),
                rows[0],
            )
            analysis = services.analyses.latest_for_message(
                principal.tenant_id, uuid.UUID(accepted.message_id)
            )
            assert analysis is not None, "fixture expected an analysis for the message"
            fields = services.analyses.fields_for(principal.tenant_id, analysis.id)
            assert fields, "fixture expected extracted fields"
            matching = next(
                (field for field in fields if field.dimension_code == row.dimension_code),
                fields[0],
            )
            return {
                "session_id": str(session_id),
                "requirement_id": str(row.id),
                "version_no": row.current_version,
                "status": row.status,
                "authority_status": row.authority_status,
                "requirement_ids": [str(item.id) for item in rows],
                "versions": {str(item.id): item.current_version for item in rows},
                "message_id": accepted.message_id,
                "analysis_id": str(analysis.id),
                "extracted_field_id": str(matching.id),
                "field_code": matching.field_code,
            }

    return make
