"""Reads of global reference tables + tenant membership resolution.

``tenant_id`` is resolved exclusively from an authenticated membership
(constitution V).  Nothing in this module accepts a tenant id from a request.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from roster_agent.domain.enums import MembershipStatus, TenantStatus, UserStatus
from roster_agent.infrastructure.db.models.question_plan import QuestionTemplateVersion
from roster_agent.infrastructure.db.models.tenant import (
    MembershipRoleAssignment,
    MembershipScope,
    RoleDefinition,
    Tenant,
    TenantMembership,
    User,
)


class ReferenceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def tenant_by_code(self, code: str) -> Tenant | None:
        return self.session.execute(select(Tenant).where(Tenant.code == code)).scalar_one_or_none()

    def tenant(self, tenant_id: uuid.UUID) -> Tenant | None:
        return self.session.get(Tenant, tenant_id)

    def user(self, user_id: uuid.UUID) -> User | None:
        return self.session.get(User, user_id)

    def user_by_external_identity(self, issuer: str, subject: str) -> User | None:
        stmt = select(User).where(User.external_issuer == issuer, User.external_subject == subject)
        return self.session.execute(stmt).scalar_one_or_none()

    def active_membership(self, *, tenant_id: uuid.UUID, user_id: uuid.UUID) -> TenantMembership | None:
        stmt = select(TenantMembership).where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id == user_id,
            TenantMembership.status == MembershipStatus.ACTIVE.value,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def memberships_for_user(self, user_id: uuid.UUID) -> list[TenantMembership]:
        stmt = (
            select(TenantMembership)
            .where(
                TenantMembership.user_id == user_id,
                TenantMembership.status == MembershipStatus.ACTIVE.value,
            )
            .order_by(TenantMembership.joined_at)
        )
        return list(self.session.execute(stmt).scalars())

    def roles_for_membership(self, tenant_id: uuid.UUID, membership_id: uuid.UUID) -> set[str]:
        stmt = select(MembershipRoleAssignment.role_code).where(
            MembershipRoleAssignment.tenant_id == tenant_id,
            MembershipRoleAssignment.membership_id == membership_id,
            MembershipRoleAssignment.revoked_at.is_(None),
        )
        return set(self.session.execute(stmt).scalars())

    def scopes_for_membership(
        self, tenant_id: uuid.UUID, membership_id: uuid.UUID, *, now: datetime | None = None
    ) -> list[MembershipScope]:
        now = now or datetime.now(UTC)
        stmt = select(MembershipScope).where(
            MembershipScope.tenant_id == tenant_id,
            MembershipScope.membership_id == membership_id,
        )
        rows = list(self.session.execute(stmt).scalars())
        return [
            row
            for row in rows
            if (row.valid_from is None or row.valid_from <= now)
            and (row.valid_to is None or row.valid_to >= now)
        ]

    def ensure_tenant_active(self, tenant_id: uuid.UUID) -> Tenant:
        from roster_agent.domain.errors import AuthorizationDenied, ResourceNotFound

        tenant = self.tenant(tenant_id)
        if tenant is None:
            raise ResourceNotFound("Tenant not found")
        if tenant.status != TenantStatus.ACTIVE.value:
            raise AuthorizationDenied("Tenant is disabled")
        return tenant

    def user_active(self, user_id: uuid.UUID) -> bool:
        user = self.session.get(User, user_id)
        return user is not None and user.status == UserStatus.ACTIVE.value

    def role_codes(self) -> list[str]:
        return list(self.session.execute(select(RoleDefinition.role_code)).scalars())

    def template(self, template_code: str, version: str) -> QuestionTemplateVersion | None:
        stmt = select(QuestionTemplateVersion).where(
            QuestionTemplateVersion.template_code == template_code,
            QuestionTemplateVersion.version == version,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_templates(self) -> list[QuestionTemplateVersion]:
        stmt = select(QuestionTemplateVersion).order_by(
            QuestionTemplateVersion.template_code, QuestionTemplateVersion.published_at
        )
        return list(self.session.execute(stmt).scalars())

    def latest_template(self, template_code: str) -> QuestionTemplateVersion | None:
        stmt = (
            select(QuestionTemplateVersion)
            .where(
                QuestionTemplateVersion.template_code == template_code,
                QuestionTemplateVersion.status == "PUBLISHED",
            )
            .order_by(QuestionTemplateVersion.published_at.desc())
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none()
