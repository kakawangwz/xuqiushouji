"""Session table (data-model.md §3.2)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import ScenarioType, SessionStatus
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_sessions_created_by_users"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(32), nullable=False)
    template_code: Mapped[str] = mapped_column(String(64), nullable=False)
    template_version: Mapped[str] = mapped_column(String(32), nullable=False)
    declared_business_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    scope_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="INIT")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    question_plan_revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    next_input_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    next_process_input_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    next_message_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    next_event_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    #: No FK: messages reference sessions, so a FK here would be circular.
    processing_blocked_message_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    processing_block_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    #: Single-turn confirmation/withdrawal (and later discrepancy) context.
    pending_action_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_sessions_tenant_id_id"),
        Index("ix_sessions_tenant_updated", "tenant_id", text("updated_at DESC")),
        Index(
            "uq_sessions_idempotency",
            "tenant_id",
            "created_by",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_sessions_tenant_status", "tenant_id", "status"),
        enum_check("status", SessionStatus, "status_allowed"),
        enum_check("scenario_type", ScenarioType, "scenario_type_allowed"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint("question_plan_revision >= 1", name="question_plan_revision_positive"),
        CheckConstraint("next_input_seq >= 1", name="next_input_seq_positive"),
        CheckConstraint("next_process_input_seq >= 1", name="next_process_input_seq_positive"),
        CheckConstraint("next_message_order >= 1", name="next_message_order_positive"),
        CheckConstraint("next_event_seq >= 1", name="next_event_seq_positive"),
    )
