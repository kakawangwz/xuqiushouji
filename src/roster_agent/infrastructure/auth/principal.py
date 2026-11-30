"""Authenticated principal.

``tenant_id`` comes from an active membership row -- never from the request
body or query string (constitution V).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from roster_agent.domain.enums import RoleCode, ScopeType


@dataclass(frozen=True, slots=True)
class ScopeGrant:
    scope_type: ScopeType
    scope_code: str


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    membership_id: uuid.UUID
    display_name: str
    roles: frozenset[RoleCode]
    scopes: tuple[ScopeGrant, ...] = ()
    request_id: str | None = None

    def has_role(self, *roles: RoleCode) -> bool:
        return any(role in self.roles for role in roles)

    @property
    def is_platform_admin(self) -> bool:
        return RoleCode.PLATFORM_ADMIN in self.roles

    def scope_codes(self, scope_type: ScopeType) -> frozenset[str]:
        return frozenset(s.scope_code for s in self.scopes if s.scope_type is scope_type)

    def all_scope_codes(self) -> frozenset[str]:
        return frozenset(s.scope_code for s in self.scopes)
