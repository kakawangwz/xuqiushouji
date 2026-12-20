"""Append-only audit events and controlled deletion requests (§3.5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import (
    AuditResultStatus,
    DeletionRequestStatus,
    DeletionResourceType,
)
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_audit_events_actor_user_id_users"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result_status: Mapped[str] = mapped_column(String(16), nullable=False)
    source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    before_json_redacted: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    after_json_redacted: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        Index("ix_audit_events_resource", "tenant_id", "resource_type", "resource_id"),
        Index("ix_audit_events_created", "tenant_id", text("created_at DESC")),
        enum_check("result_status", AuditResultStatus, "result_status_allowed"),
    )


class DeletionRequest(Base):
    __tablename__ = "deletion_requests"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requested_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_deletion_requests_requested_by_users"), nullable=False
    )
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_ids_json: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    legal_basis: Mapped[str] = mapped_column(String(500), nullable=False)
    retention_policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="PENDING_APPROVAL")
    approval_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_deletion_requests_approved_by_users"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_deletion_requests_rejected_by_users"), nullable=True
    )
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_deletion_requests_executed_by_users"), nullable=True
    )
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_deletion_requests_tenant_id_id"),
        UniqueConstraint(
            "tenant_id",
            "requested_by",
            "idempotency_key",
            name="uq_deletion_requests_idempotency",
        ),
        Index("ix_deletion_requests_pending", "tenant_id", "status", "created_at"),
        enum_check("status", DeletionRequestStatus, "status_allowed"),
        enum_check("resource_type", DeletionResourceType, "resource_type_allowed"),
        # Separation of duties is enforced in the service *and* in the database.
        CheckConstraint(
            "approved_by IS NULL OR approved_by <> requested_by",
            name="approver_not_requester",
        ),
        CheckConstraint(
            "executed_by IS NULL OR executed_by <> requested_by",
            name="executor_not_requester",
        ),
    )


#: Actions written to ``audit_events`` by the application (documentation + tests).
AUDIT_ACTIONS: tuple[str, ...] = (
    "auth.login",
    "auth.denied",
    "session.created",
    "session.control",
    "session.reopened",
    "session.updated",
    "session.paused_reset",
    "session.scope_changed",
    "session.scenario_changed",
    "message.accepted",
    "message.processing_failed",
    "message.skipped_processing",
    "analysis.correction",
    "requirement.created",
    "requirement.updated",
    "requirement.confirmed",
    "requirement.withdrawn",
    "requirement.status_changed",
    "authority.verified",
    "conflict.resolved",
    "report.generated",
    "report.exported",
    "deletion.requested",
    "deletion.approved",
    "deletion.rejected",
    "deletion.executed",
    "emergency_access.requested",
    "emergency_access.approved",
    "emergency_access.rejected",
    "admin.emergency_access",
    "reference.seeded",
)
