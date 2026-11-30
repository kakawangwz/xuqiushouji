"""Evidence and follow-up tables (data-model.md §3.3)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import (
    EvidenceType,
    FollowUpStatus,
    FollowUpType,
)
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class Evidence(Base):
    __tablename__ = "evidences"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requirement_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    requirement_version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    source_analysis_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    source_extracted_field_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    source_start_utf16: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_end_utf16: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote_redacted: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_evidences_actor_user_id_users"), nullable=True
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id"],
            ["requirements.tenant_id", "requirements.id"],
            name="fk_evidences_requirement_tenant",
        ),
        enum_check("evidence_type", EvidenceType, "evidence_type_allowed"),
        CheckConstraint(
            "(source_start_utf16 IS NULL AND source_end_utf16 IS NULL) "
            "OR (source_start_utf16 >= 0 AND source_end_utf16 > source_start_utf16)",
            name="evidence_span_ordered",
        ),
    )


class FollowUp(Base):
    __tablename__ = "follow_ups"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requirement_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    follow_up_type: Mapped[str] = mapped_column(String(32), nullable=False)
    todo: Mapped[str] = mapped_column(String(1000), nullable=False)
    responsible_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_follow_ups_owner_user_id_users"), nullable=True
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    dependency_material: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="OPEN")
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id"],
            ["requirements.tenant_id", "requirements.id"],
            name="fk_follow_ups_requirement_tenant",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_follow_ups_tenant_id_id"),
        enum_check("follow_up_type", FollowUpType, "follow_up_type_allowed"),
        enum_check("status", FollowUpStatus, "status_allowed"),
    )
