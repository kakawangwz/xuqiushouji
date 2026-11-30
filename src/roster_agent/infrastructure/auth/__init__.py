"""Authentication adapters (local transitional accounts + OIDC)."""

from roster_agent.infrastructure.auth.principal import Principal, ScopeGrant
from roster_agent.infrastructure.auth.service import AuthError, AuthService

__all__ = ["AuthError", "AuthService", "Principal", "ScopeGrant"]
