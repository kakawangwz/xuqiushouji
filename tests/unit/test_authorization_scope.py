"""Unit: session scope authorization covers campus/department and label scopes (FR-040)."""

from __future__ import annotations

import uuid

import pytest

from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.domain.enums import RoleCode, ScopeType
from roster_agent.domain.errors import AuthorizationDenied
from roster_agent.infrastructure.auth.principal import Principal, ScopeGrant


def _principal(*scopes: tuple[ScopeType, str]) -> Principal:
    return Principal(
        user_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        display_name="tester",
        roles=frozenset({RoleCode.UNIT_MANAGER}),
        scopes=tuple(ScopeGrant(scope_type, code) for scope_type, code in scopes),
    )


def test_org_unit_labels_are_normalized_for_authorization() -> None:
    authz = AuthorizationService()
    principal = _principal((ScopeType.ORG_UNIT, "WARD_GENERAL"))
    authz.ensure_can_write_scope(principal, {"org_unit_labels": ["普通病区"]})
    with pytest.raises(AuthorizationDenied):
        authz.ensure_can_write_scope(principal, {"org_unit_labels": ["ICU"]})
    with pytest.raises(AuthorizationDenied):
        authz.ensure_can_write_scope(principal, {"org_unit_labels": ["未知病区"]})


def test_campus_and_department_scopes_are_enforced() -> None:
    authz = AuthorizationService()
    principal = _principal((ScopeType.CAMPUS, "C1"), (ScopeType.DEPARTMENT, "D1"))
    authz.ensure_can_write_scope(principal, {"campus_codes": ["C1"]})
    authz.ensure_can_write_scope(principal, {"department_codes": ["D1"]})
    with pytest.raises(AuthorizationDenied):
        authz.ensure_can_write_scope(principal, {"campus_codes": ["C2"]})
    with pytest.raises(AuthorizationDenied):
        authz.ensure_can_write_scope(principal, {"department_codes": ["D2"]})


def test_unscoped_principal_is_tenant_wide() -> None:
    authz = AuthorizationService()
    principal = _principal()
    authz.ensure_can_write_scope(principal, {"org_unit_labels": ["ICU"]})
    authz.ensure_can_write_scope(principal, {"campus_codes": ["C9"]})
    authz.ensure_can_write_scope(principal, {})
