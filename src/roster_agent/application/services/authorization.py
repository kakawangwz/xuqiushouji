"""Resource-level authorisation (FR-039/FR-040, rest-api.md §4).

Roles are coarse; the resource check adds session scope.  A denied cross-tenant
or out-of-scope lookup raises 404 so existence is never disclosed.
"""

from __future__ import annotations

from roster_agent.domain.enums import RoleCode, ScopeType
from roster_agent.domain.errors import AuthorizationDenied, ResourceNotFound
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.session import Session

#: Business roles that may create and edit within their tenant scope.
_EDIT_ROLES = frozenset({RoleCode.BUSINESS_USER, RoleCode.UNIT_MANAGER, RoleCode.PROJECT_EDITOR})
_READ_ROLES = frozenset(
    {
        RoleCode.BUSINESS_USER,
        RoleCode.UNIT_MANAGER,
        RoleCode.PROJECT_EDITOR,
        RoleCode.POLICY_VERIFIER,
        RoleCode.TENANT_ADMIN,
    }
)


class AuthorizationService:
    # -- session scope -------------------------------------------------------
    @staticmethod
    def _session_org_units(session: Session) -> frozenset[str]:
        scope = session.scope_json or {}
        codes: set[str] = set()
        for key in ("org_unit_codes", "org_unit_code"):
            value = scope.get(key)
            if isinstance(value, str):
                codes.add(value)
            elif isinstance(value, list | tuple):
                codes.update(str(item) for item in value)
        return frozenset(codes)

    def _within_scope(self, principal: Principal, session: Session) -> bool:
        session_units = self._session_org_units(session)
        if not session_units:
            return True
        principal_units = principal.scope_codes(ScopeType.ORG_UNIT)
        if not principal_units:
            # Users without explicit scope grants are tenant-wide for business
            # roles; scope grants exist to *narrow* access, not grant it.
            return True
        return bool(session_units & principal_units)

    # -- guards --------------------------------------------------------------
    def ensure_can_create_session(self, principal: Principal) -> None:
        if not principal.has_role(
            RoleCode.BUSINESS_USER, RoleCode.UNIT_MANAGER, RoleCode.PROJECT_EDITOR, RoleCode.TENANT_ADMIN
        ):
            raise AuthorizationDenied(
                "Role may not create requirement-collection sessions",
                details={"roles": sorted(r.value for r in principal.roles)},
            )

    def ensure_can_read(self, principal: Principal, session: Session) -> None:
        if principal.is_platform_admin:
            # Platform admin has no default business access (emergency only).
            raise ResourceNotFound("Session not found")
        if not principal.has_role(*_READ_ROLES):
            raise ResourceNotFound("Session not found")
        if session.tenant_id != principal.tenant_id:
            raise ResourceNotFound("Session not found")
        if not self._within_scope(principal, session):
            raise ResourceNotFound("Session not found")

    def ensure_can_write(self, principal: Principal, session: Session) -> None:
        self.ensure_can_read(principal, session)
        if not principal.has_role(*_EDIT_ROLES):
            raise AuthorizationDenied("Role may not edit session content")
        if not self._within_scope(principal, session):
            raise AuthorizationDenied("Session is outside the authorised scope")

    def ensure_can_generate_report(self, principal: Principal, session: Session) -> None:
        self.ensure_can_write(principal, session)

    def ensure_can_verify_authority(self, principal: Principal) -> None:
        if not principal.has_role(RoleCode.POLICY_VERIFIER):
            raise AuthorizationDenied("Only POLICY_VERIFIER may verify authority sources")

    def ensure_can_request_deletion(self, principal: Principal) -> None:
        if not principal.has_role(RoleCode.TENANT_ADMIN, RoleCode.PLATFORM_ADMIN):
            raise AuthorizationDenied("Only tenant or platform administrators may request deletion")

    def ensure_can_decide_deletion(self, principal: Principal, requested_by: str) -> None:
        if not principal.is_platform_admin:
            raise AuthorizationDenied("Only PLATFORM_ADMIN may approve, reject or execute deletion")
        if str(principal.user_id) == requested_by:
            # Separation of duties (FR-042).
            raise AuthorizationDenied(
                "A deleter may not approve or execute their own request",
                details={"code": "SEPARATION_OF_DUTIES"},
            )
