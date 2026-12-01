"""Emergency access request workflow (T159, approved 2026-12-01).

A ``PLATFORM_ADMIN`` requests read access to one resource; a *different*
platform admin approves; the requester executes a single read within a short
window.  Every step is audited.  The row is tenant-owned and RLS-protected.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import EmergencyAccessResourceType, EmergencyAccessStatus
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class EmergencyAccessRequest(Base):
    __tablename__ = "emergency_access_requests"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    requested_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_emergency_access_requests_requested_by_users"),
        nullable=False,
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_emergency_access_requests_approved_by_users"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="PENDING_APPROVAL")
    decision_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_emergency_access_requests_executed_by_users"),
        nullable=True,
    )
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "id", name="uq_emergency_access_requests_tenant_id_id"
        ),
        UniqueConstraint(
            "tenant_id",
            "requested_by",
            "idempotency_key",
            name="uq_emergency_access_requests_idempotency",
        ),
        Index("ix_emergency_access_requests_pending", "tenant_id", "status", "created_at"),
        enum_check("status", EmergencyAccessStatus, "status_allowed"),
        enum_check("resource_type", EmergencyAccessResourceType, "resource_type_allowed"),
        # Approval must come from another platform admin (service also checks).
        CheckConstraint(
            "approved_by IS NULL OR approved_by <> requested_by",
            name="approver_not_requester",
        ),
    )
