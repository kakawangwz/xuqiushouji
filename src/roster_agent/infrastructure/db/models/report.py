"""Report requests and immutable snapshots (data-model.md §3.5)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import ReportRequestStatus, ReportSnapshotStatus, ReportType
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class ReportRequest(Base):
    __tablename__ = "report_requests"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_report_requests_requested_by_users"), nullable=False
    )
    report_type: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Input barrier: only messages with input_seq <= this may be claimed parsed.
    requested_after_input_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="QUEUED")
    report_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["sessions.tenant_id", "sessions.id"],
            name="fk_report_requests_session_tenant",
        ),
        UniqueConstraint(
            "tenant_id",
            "session_id",
            "idempotency_key",
            name="uq_report_requests_idempotency",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_report_requests_tenant_id_id"),
        Index("ix_report_requests_pending", "tenant_id", "status", "created_at"),
        enum_check("report_type", ReportType, "report_type_allowed"),
        enum_check("status", ReportRequestStatus, "status_allowed"),
        CheckConstraint("requested_after_input_seq >= 0", name="barrier_non_negative"),
    )


class ReportSnapshot(Base):
    __tablename__ = "report_snapshots"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(16), nullable=False)
    report_version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_md: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="READY")
    generated_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_report_snapshots_generated_by_users"), nullable=False
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["sessions.tenant_id", "sessions.id"],
            name="fk_report_snapshots_session_tenant",
        ),
        UniqueConstraint(
            "tenant_id",
            "session_id",
            "report_type",
            "report_version",
            name="uq_report_snapshots_version",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_report_snapshots_tenant_id_id"),
        enum_check("report_type", ReportType, "report_type_allowed"),
        enum_check("status", ReportSnapshotStatus, "status_allowed"),
        CheckConstraint("report_version >= 1", name="report_version_positive"),
        CheckConstraint("snapshot_revision >= 1", name="snapshot_revision_positive"),
    )
