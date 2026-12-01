"""Security: unauthorised session access and tenant isolation (T142).

A second tenant with one ``BUSINESS_USER`` is seeded through the migration
account (never ``app_runtime``).  Its token can only see its own tenant, so any
attempt to read or write a pilot-tenant session/requirement must return 404
without disclosing existence.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session as OrmSession

from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import MembershipStatus, RoleCode
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.models.tenant import (
    MembershipRoleAssignment,
    Tenant,
    TenantMembership,
    User,
)
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository

pytestmark = pytest.mark.security

BASE = "/api/v1"
# ``zz-`` keeps this fixture tenant after the seeded ``pilot-hospital`` when
# other suites select the first tenant by ``ORDER BY code`` (e.g. RLS tests).
OTHER_TENANT_CODE = "zz-cross-tenant-test"
OTHER_SUBJECT = "cross.tenant.user"
OTHER_PASSWORD = "Cross-Tenant-2026!"


@pytest.fixture(scope="module")
def second_tenant_user(principal_bundle) -> None:
    settings = get_settings()
    if settings.is_production:
        pytest.skip("refusing to seed a cross-tenant test identity in production")
    engine = create_engine(settings.migration_database_url, future=True)
    try:
        with OrmSession(engine) as db:
            tenant = db.execute(
                select(Tenant).where(Tenant.code == OTHER_TENANT_CODE)
            ).scalar_one_or_none()
            if tenant is None:
                tenant = Tenant(
                    code=OTHER_TENANT_CODE,
                    name="跨租户测试医院",
                    timezone="Asia/Shanghai",
                )
                db.add(tenant)
                db.flush()
            user = db.execute(
                select(User).where(
                    User.external_issuer == "local",
                    User.external_subject == OTHER_SUBJECT,
                )
            ).scalar_one_or_none()
            if user is None:
                auth = AuthService(settings, ReferenceRepository(db))
                user = User(
                    external_issuer="local",
                    external_subject=OTHER_SUBJECT,
                    display_name="跨租户业务用户",
                    password_hash=auth.hash_password(OTHER_PASSWORD),
                )
                db.add(user)
                db.flush()
            db.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": str(tenant.id)},
            )
            membership = db.execute(
                select(TenantMembership).where(
                    TenantMembership.tenant_id == tenant.id,
                    TenantMembership.user_id == user.id,
                )
            ).scalar_one_or_none()
            if membership is None:
                membership = TenantMembership(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    status=MembershipStatus.ACTIVE.value,
                )
                db.add(membership)
                db.flush()
            active_role = db.execute(
                select(MembershipRoleAssignment).where(
                    MembershipRoleAssignment.tenant_id == tenant.id,
                    MembershipRoleAssignment.membership_id == membership.id,
                    MembershipRoleAssignment.role_code == RoleCode.BUSINESS_USER.value,
                    MembershipRoleAssignment.revoked_at.is_(None),
                )
            ).scalar_one_or_none()
            if active_role is None:
                db.add(
                    MembershipRoleAssignment(
                        tenant_id=tenant.id,
                        membership_id=membership.id,
                        role_code=RoleCode.BUSINESS_USER.value,
                        granted_by=user.id,
                    )
                )
            db.commit()
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def second_tenant_headers(api_client, second_tenant_user) -> dict[str, str]:
    response = api_client.post(
        f"{BASE}/auth/login",
        json={"issuer": "local", "subject": OTHER_SUBJECT, "password": OTHER_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["access_token"]
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_second_tenant_user_is_isolated(
    api_client,
    business_headers: dict[str, str],
    second_tenant_headers: dict[str, str],
    requirement_factory,
) -> None:
    pilot_me = api_client.get(f"{BASE}/auth/me", headers=business_headers)
    other_me = api_client.get(f"{BASE}/auth/me", headers=second_tenant_headers)
    assert pilot_me.status_code == 200 and other_me.status_code == 200
    assert other_me.json()["tenant_id"] != pilot_me.json()["tenant_id"]
    assert "BUSINESS_USER" in other_me.json()["roles"]

    requirement = requirement_factory()
    session_id = str(requirement["session_id"])
    requirement_id = str(requirement["requirement_id"])

    # The pilot token keeps working for its owner.
    own = api_client.get(f"{BASE}/sessions/{session_id}", headers=business_headers)
    assert own.status_code == 200

    # Cross-tenant reads and writes return 404, never 403/200: existence is not disclosed.
    session_response = api_client.get(
        f"{BASE}/sessions/{session_id}", headers=second_tenant_headers
    )
    assert session_response.status_code == 404
    assert session_response.json()["code"] == "RESOURCE_NOT_FOUND"

    requirement_response = api_client.get(
        f"{BASE}/requirements/{requirement_id}", headers=second_tenant_headers
    )
    assert requirement_response.status_code == 404
    assert requirement_response.json()["code"] == "RESOURCE_NOT_FOUND"

    patch_response = api_client.patch(
        f"{BASE}/requirements/{requirement_id}",
        headers=second_tenant_headers,
        json={"expected_version": int(requirement["version_no"]), "title": "跨租户越权"},
    )
    assert patch_response.status_code == 404
    assert patch_response.json()["code"] == "RESOURCE_NOT_FOUND"

    message_response = api_client.post(
        f"{BASE}/sessions/{session_id}/messages",
        headers={**second_tenant_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"content": "跨租户消息"},
    )
    assert message_response.status_code == 404
    assert message_response.json()["code"] == "RESOURCE_NOT_FOUND"

    # The second tenant sees an empty list, not the pilot tenant's session.
    listed = api_client.get(f"{BASE}/sessions", headers=second_tenant_headers)
    assert listed.status_code == 200
    assert listed.json()["items"] == []


def test_unit_manager_cannot_read_out_of_scope_session(
    api_client, business_headers: dict[str, str], tenant_admin_headers: dict[str, str]
) -> None:
    # wang.nurse has UNIT_MANAGER scope ORG_UNIT=WARD_GENERAL only.  The
    # tenant admin (no scope grants) creates an ICU session for the read test.
    created = api_client.post(
        f"{BASE}/sessions",
        headers={**tenant_admin_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "title": f"范围外会话 {uuid.uuid4().hex[:6]}",
            "scope": {"org_unit_codes": ["ICU"]},
        },
    )
    assert created.status_code == 201, created.text
    session_id = created.json()["session_id"]
    response = api_client.get(f"{BASE}/sessions/{session_id}", headers=business_headers)
    assert response.status_code == 404
    assert response.json()["code"] == "RESOURCE_NOT_FOUND"


def test_unit_manager_cannot_create_out_of_scope_label_session(
    api_client, business_headers: dict[str, str]
) -> None:
    response = api_client.post(
        f"{BASE}/sessions",
        headers={**business_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "title": f"范围外标签会话 {uuid.uuid4().hex[:6]}",
            "scope": {"org_unit_labels": ["ICU"]},
        },
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_unit_manager_can_create_known_label_session(
    api_client, business_headers: dict[str, str]
) -> None:
    response = api_client.post(
        f"{BASE}/sessions",
        headers={**business_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "title": f"范围内标签会话 {uuid.uuid4().hex[:6]}",
            "scope": {"org_unit_labels": ["普通病区"]},
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["scenario_type"] == "NEW_SYSTEM"
