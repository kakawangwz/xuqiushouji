"""Tenant, user and RBAC tables (data-model.md §3.1)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import (
    MembershipStatus,
    ScopeType,
    TenantStatus,
    UserStatus,
)
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class Tenant(Base):
    """Global reference table: written by the migration/seed role only."""

    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="ACTIVE")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Shanghai")
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (enum_check("status", TenantStatus, "status_allowed"),)


class User(Base):
    """Global reference table: identities are shared across tenants."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    external_issuer: Mapped[str] = mapped_column(String(200), nullable=False)
    external_subject: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    #: Only populated for transitional local accounts; never serialised to API.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="ACTIVE")
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("external_issuer", "external_subject", name="uq_users_external_identity"),
        enum_check("status", UserStatus, "status_allowed"),
    )


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_tenant_memberships_user_id_users"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="ACTIVE")
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_memberships_tenant_user"),
        UniqueConstraint("tenant_id", "id", name="uq_tenant_memberships_tenant_id_id"),
        enum_check("status", MembershipStatus, "status_allowed"),
    )


class RoleDefinition(Base):
    """Global reference table for the six system roles (never a business title)."""

    __tablename__ = "role_definitions"

    id: Mapped[uuid.UUID] = uuid_pk()
    role_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role_category: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = created_at_column()


class MembershipRoleAssignment(Base):
    __tablename__ = "membership_role_assignments"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    membership_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    role_code: Mapped[str] = mapped_column(
        ForeignKey("role_definitions.role_code", name="fk_mra_role_code_role_definitions"),
        nullable=False,
    )
    granted_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_mra_granted_by_users"), nullable=False
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "membership_id"],
            ["tenant_memberships.tenant_id", "tenant_memberships.id"],
            name="fk_mra_membership_tenant",
        ),
        Index(
            "uq_mra_active_role",
            "tenant_id",
            "membership_id",
            "role_code",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )


class MembershipScope(Base):
    __tablename__ = "membership_scopes"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    membership_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    scope_code: Mapped[str] = mapped_column(String(64), nullable=False)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "membership_id"],
            ["tenant_memberships.tenant_id", "tenant_memberships.id"],
            name="fk_membership_scopes_membership_tenant",
        ),
        UniqueConstraint(
            "tenant_id",
            "membership_id",
            "scope_type",
            "scope_code",
            name="uq_membership_scopes_scope",
        ),
        enum_check("scope_type", ScopeType, "scope_type_allowed"),
    )
