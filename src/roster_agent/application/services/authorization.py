"""Resource-level authorisation (FR-039/FR-040, rest-api.md §4).

Roles are coarse; the resource check adds session scope.  A denied cross-tenant
or out-of-scope lookup raises 404 so existence is never disclosed.
"""

from __future__ import annotations

from roster_agent.domain.enums import RoleCode, ScopeType
from roster_agent.domain.errors import AuthorizationDenied, ResourceNotFound
from roster_agent.domain.scope import org_unit_codes_from_labels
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
    def _scope_codes(scope: dict[str, object], key: str) -> frozenset[str]:
        value = scope.get(key)
        if isinstance(value, str):
            return frozenset({value}) if value else frozenset()
        if isinstance(value, list | tuple):
            return frozenset(str(item) for item in value if str(item))
        return frozenset()

    def _scope_within(self, principal: Principal, scope: dict[str, object]) -> bool:
        # Campus and department scopes are enforced where both sides declare
        # values; a principal without grants for that dimension is tenant-wide
        # for it (scope grants narrow access, they do not grant it).
        for key, scope_type in (
            ("campus_codes", ScopeType.CAMPUS),
            ("department_codes", ScopeType.DEPARTMENT),
        ):
            session_codes = self._scope_codes(scope, key)
            if not session_codes:
                continue
            principal_codes = principal.scope_codes(scope_type)
            if principal_codes and not (session_codes & principal_codes):
                return False

        org_codes = set(self._scope_codes(scope, "org_unit_codes"))
        org_codes |= set(self._scope_codes(scope, "org_unit_code"))
        labels_value = scope.get("org_unit_labels")
        if isinstance(labels_value, list | tuple):
            label_codes, unknown_labels = org_unit_codes_from_labels(labels_value)
        elif isinstance(labels_value, str):
            label_codes, unknown_labels = org_unit_codes_from_labels([labels_value])
        else:
            label_codes, unknown_labels = set(), set()
        org_codes |= label_codes
        principal_org_units = principal.scope_codes(ScopeType.ORG_UNIT)
        if principal_org_units:
            if unknown_labels:
                # A scoped principal cannot verify an unknown label safely.
                return False
            if org_codes and not (org_codes & principal_org_units):
                return False
        return True

    def _within_scope(self, principal: Principal, session: Session) -> bool:
        return self._scope_within(principal, session.scope_json or {})

    def ensure_can_write_scope(self, principal: Principal, scope: dict[str, object]) -> None:
        """A scope edit must not move a session outside the actor's own scope."""
        if not self._scope_within(principal, scope):
            raise AuthorizationDenied("Scope is outside the authorised unit")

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

    def ensure_platform_admin(self, principal: Principal) -> None:
        if not principal.is_platform_admin:
            raise AuthorizationDenied("Emergency access requires PLATFORM_ADMIN")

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
