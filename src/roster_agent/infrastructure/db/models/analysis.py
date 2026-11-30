"""Analysis, extracted fields, corrections and feedback (data-model.md §3.2)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import (
    AnalysisFeedbackType,
    AnalysisStatus,
    ConfidenceLevel,
    ConstraintType,
    FieldStatus,
    Intent,
    ValueType,
)
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    uuid_pk,
)


class MessageAnalysis(Base):
    __tablename__ = "message_analyses"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    message_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_status: Mapped[str] = mapped_column(String(16), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    primary_intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    secondary_intents_json: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    proposal_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    model_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    base_session_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "message_id"],
            ["messages.tenant_id", "messages.id"],
            name="fk_message_analyses_message_tenant",
        ),
        UniqueConstraint("tenant_id", "message_id", "attempt_no", name="uq_analysis_attempt"),
        UniqueConstraint("tenant_id", "id", name="uq_message_analyses_tenant_id_id"),
        enum_check("analysis_status", AnalysisStatus, "analysis_status_allowed"),
        CheckConstraint("attempt_no >= 1", name="attempt_positive"),
        CheckConstraint("base_session_revision >= 1", name="base_revision_positive"),
    )


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    analysis_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    dimension_code: Mapped[str] = mapped_column(String(48), nullable=False)
    field_code: Mapped[str] = mapped_column(String(100), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    raw_value_json: Mapped[Any] = mapped_column(JSONB, nullable=True)
    normalized_value_json: Mapped[Any] = mapped_column(JSONB, nullable=True)
    value_type: Mapped[str] = mapped_column(String(16), nullable=False)
    unit_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scope_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    constraint_type: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(8), nullable=False)
    field_status: Mapped[str] = mapped_column(String(16), nullable=False)
    source_start_utf16: Mapped[int] = mapped_column(Integer, nullable=False)
    source_end_utf16: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "analysis_id"],
            ["message_analyses.tenant_id", "message_analyses.id"],
            name="fk_extracted_fields_analysis_tenant",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_extracted_fields_tenant_id_id"),
        enum_check("value_type", ValueType, "value_type_allowed"),
        enum_check("constraint_type", ConstraintType, "constraint_type_allowed"),
        enum_check("confidence_level", ConfidenceLevel, "confidence_level_allowed"),
        enum_check("field_status", FieldStatus, "field_status_allowed"),
        CheckConstraint("source_start_utf16 >= 0", name="source_start_non_negative"),
        CheckConstraint("source_end_utf16 > source_start_utf16", name="source_span_ordered"),
    )


class AnalysisCorrection(Base):
    __tablename__ = "analysis_corrections"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    analysis_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    extracted_field_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    old_value_json: Mapped[Any] = mapped_column(JSONB, nullable=True)
    new_value_json: Mapped[Any] = mapped_column(JSONB, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_analysis_corrections_actor_users"), nullable=False
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "analysis_id"],
            ["message_analyses.tenant_id", "message_analyses.id"],
            name="fk_analysis_corrections_analysis_tenant",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_analysis_corrections_tenant_id_id"),
    )


class AnalysisFeedback(Base):
    __tablename__ = "analysis_feedback"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    analysis_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_analysis_feedback_actor_users"), nullable=False
    )
    feedback_type: Mapped[str] = mapped_column(String(24), nullable=False)
    comment: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "analysis_id"],
            ["message_analyses.tenant_id", "message_analyses.id"],
            name="fk_analysis_feedback_analysis_tenant",
        ),
        enum_check("feedback_type", AnalysisFeedbackType, "feedback_type_allowed"),
    )


# Kept for explicitness: intents are validated in Pydantic, the DB stores the
# canonical string.  This tuple fails fast if an enum member is renamed.
_CANONICAL_INTENTS: tuple[str, ...] = tuple(intent.value for intent in Intent)
