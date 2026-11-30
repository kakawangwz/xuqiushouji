"""Conflicts and their version-scoped requirement links (data-model.md §3.4)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import (
    ConflictStatus,
    ConflictType,
    DetectorType,
    ImpactLevel,
    RequirementStatus,
)
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class Conflict(Base):
    __tablename__ = "conflicts"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    conflict_type: Mapped[str] = mapped_column(String(32), nullable=False)
    #: Deterministic rule that produced the conflict (reproducibility).
    rule_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    impact_level: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    detector_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="OPEN")
    resolution_question: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    resolution_summary: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_conflicts_resolved_by_users"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["sessions.tenant_id", "sessions.id"],
            name="fk_conflicts_session_tenant",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_conflicts_tenant_id_id"),
        enum_check("conflict_type", ConflictType, "conflict_type_allowed"),
        enum_check("impact_level", ImpactLevel, "impact_level_allowed"),
        enum_check("detector_type", DetectorType, "detector_type_allowed"),
        enum_check("status", ConflictStatus, "status_allowed"),
    )


class ConflictRequirement(Base):
    """Composite primary key preserves both sides and their exact versions."""

    __tablename__ = "conflict_requirements"

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    conflict_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    requirement_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    requirement_version_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    status_before_conflict: Mapped[str] = mapped_column(String(24), nullable=False)
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "conflict_id"],
            ["conflicts.tenant_id", "conflicts.id"],
            name="fk_conflict_requirements_conflict_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id", "requirement_version_no"],
            [
                "requirement_versions.tenant_id",
                "requirement_versions.requirement_id",
                "requirement_versions.version_no",
            ],
            name="fk_conflict_requirements_version",
        ),
        enum_check("status_before_conflict", RequirementStatus, "status_before_allowed"),
    )
