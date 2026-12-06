"""Authentication: local transitional accounts and OIDC bearer tokens.

Both modes end at the same place: an ``AuthenticatedIdentity`` containing the
user and tenant, which is then resolved into a :class:`Principal` against the
database (roles/scopes are never trusted from the token).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from roster_agent.config.settings import Settings
from roster_agent.domain.enums import MembershipStatus, RoleCode, ScopeType, UserStatus
from roster_agent.domain.errors import Unauthenticated
from roster_agent.infrastructure.auth.principal import Principal, ScopeGrant
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository

LOCAL_ISSUER = "local"


class AuthError(Unauthenticated):
    pass


@dataclass(frozen=True, slots=True)
class AuthenticatedIdentity:
    user_id: uuid.UUID
    tenant_id: uuid.UUID


class AuthService:
    def __init__(self, settings: Settings, references: ReferenceRepository) -> None:
        self.settings = settings
        self.references = references
        self._hasher = PasswordHasher()

    # -- local accounts ------------------------------------------------------
    def hash_password(self, password: str) -> str:
        return self._hasher.hash(password)

    def login_local(self, subject: str, password: str) -> tuple[str, int]:
        user = self.references.user_by_external_identity(LOCAL_ISSUER, subject)
        if user is None or not user.password_hash:
            raise AuthError("Invalid credentials")
        try:
            self._hasher.verify(user.password_hash, password)
        except VerifyMismatchError as exc:
            raise AuthError("Invalid credentials") from exc
        if self._hasher.check_needs_rehash(user.password_hash):
            user.password_hash = self._hasher.hash(password)
        # The self-read policy on tenant_memberships is keyed to app.user_id.
        from sqlalchemy import text

        self.references.session.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": str(user.id)},
        )
        memberships = self.references.memberships_for_user(user.id)
        active = [m for m in memberships if m.status == MembershipStatus.ACTIVE.value]
        if not active:
            raise AuthError("No active tenant membership")
        membership = active[0]
        token = self._issue_token(user.id, membership.tenant_id, membership.id)
        return token, self.settings.local_auth_token_ttl_seconds

    def dev_login(self, subject: str) -> tuple[str, int, str]:
        """Issue a real local token without a password (dev harness only).

        The caller must enforce the environment gate and subject allowlist.
        Tenant membership, Principal resolution, RLS and the token format are
        identical to password login.
        """
        user = self.references.user_by_external_identity(LOCAL_ISSUER, subject)
        if user is None or user.status != UserStatus.ACTIVE.value:
            raise AuthError("Dev login is unavailable for this subject")
        self._set_user_context(user.id)
        active = [
            membership
            for membership in self.references.memberships_for_user(user.id)
            if membership.status == MembershipStatus.ACTIVE.value
        ]
        if not active:
            raise AuthError("No active tenant membership")
        membership = active[0]
        token = self._issue_token(user.id, membership.tenant_id, membership.id)
        return token, self.settings.local_auth_token_ttl_seconds, user.display_name

    def dev_users(self, subjects: list[str]) -> list[tuple[str, str]]:
        """Return allowlisted subjects that resolve to an active membership."""
        resolved: list[tuple[str, str]] = []
        for subject in subjects:
            user = self.references.user_by_external_identity(LOCAL_ISSUER, subject)
            if user is None or user.status != UserStatus.ACTIVE.value:
                continue
            self._set_user_context(user.id)
            active = [
                membership
                for membership in self.references.memberships_for_user(user.id)
                if membership.status == MembershipStatus.ACTIVE.value
            ]
            if active:
                resolved.append((subject, user.display_name))
        return resolved

    def _set_user_context(self, user_id: uuid.UUID) -> None:
        # The self-read policy on tenant_memberships is keyed to app.user_id.
        from sqlalchemy import text

        self.references.session.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": str(user_id)},
        )

    def _issue_token(self, user_id: uuid.UUID, tenant_id: uuid.UUID, membership_id: uuid.UUID) -> str:
        now = datetime.now(UTC)
        claims = {
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "membership_id": str(membership_id),
            "iss": LOCAL_ISSUER,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=self.settings.local_auth_token_ttl_seconds)).timestamp()),
            "jti": str(uuid.uuid4()),
        }
        return jwt.encode(claims, self.settings.local_auth_secret, algorithm="HS256")

    # -- token verification --------------------------------------------------
    def identity_from_token(self, token: str) -> AuthenticatedIdentity:
        if self.settings.auth_mode == "local":
            return self._local_identity(token)
        return self._oidc_identity(token)

    def _local_identity(self, token: str) -> AuthenticatedIdentity:
        try:
            claims = jwt.decode(
                token,
                self.settings.local_auth_secret,
                algorithms=["HS256"],
                issuer=LOCAL_ISSUER,
                options={"require": ["exp", "sub", "tenant_id"]},
            )
        except jwt.PyJWTError as exc:
            raise AuthError("Invalid or expired token") from exc
        try:
            return AuthenticatedIdentity(
                user_id=uuid.UUID(claims["sub"]), tenant_id=uuid.UUID(claims["tenant_id"])
            )
        except (KeyError, ValueError) as exc:
            raise AuthError("Invalid token claims") from exc

    def _oidc_identity(self, token: str) -> AuthenticatedIdentity:
        from roster_agent.infrastructure.auth.oidc import verify_oidc_token

        claims = verify_oidc_token(token, self.settings)
        subject = str(claims.get("sub") or "")
        issuer = str(claims.get("iss") or self.settings.oidc_issuer or "")
        user = self.references.user_by_external_identity(issuer, subject)
        if user is None:
            raise AuthError("Unknown identity")
        memberships = self.references.memberships_for_user(user.id)
        active = [m for m in memberships if m.status == MembershipStatus.ACTIVE.value]
        if not active:
            raise AuthError("No active tenant membership")
        # Multi-tenant OIDC users select via a claim issued by the IdP.
        tenant_claim = claims.get("tenant_id")
        if tenant_claim:
            active = [m for m in active if str(m.tenant_id) == str(tenant_claim)] or active
        return AuthenticatedIdentity(user_id=user.id, tenant_id=active[0].tenant_id)

    # -- principal resolution ------------------------------------------------
    def principal_for(self, identity: AuthenticatedIdentity) -> Principal:
        self.references.ensure_tenant_active(identity.tenant_id)
        if not self.references.user_active(identity.user_id):
            raise AuthError("User is disabled")
        membership = self.references.active_membership(tenant_id=identity.tenant_id, user_id=identity.user_id)
        if membership is None:
            raise AuthError("No active membership for this tenant")
        raw_roles = self.references.roles_for_membership(identity.tenant_id, membership.id)
        roles = frozenset(RoleCode(code) for code in raw_roles if code in RoleCode.__members__)
        scopes = tuple(
            ScopeGrant(scope_type=ScopeType(row.scope_type), scope_code=row.scope_code)
            for row in self.references.scopes_for_membership(identity.tenant_id, membership.id)
        )
        user = self.references.user(identity.user_id)
        return Principal(
            user_id=identity.user_id,
            tenant_id=identity.tenant_id,
            membership_id=membership.id,
            display_name=user.display_name if user else "",
            roles=roles,
            scopes=scopes,
        )
