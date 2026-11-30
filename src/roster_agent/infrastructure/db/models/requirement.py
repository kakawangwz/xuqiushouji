"""Requirement, version, field-value, confirmation and authority tables (§3.3)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import (
    ActorType,
    AuthorityStatus,
    ConfirmationMethod,
    ConstraintType,
    DimensionCode,
    FieldStatus,
    PriorityStatus,
    ReasonCode,
    RequirementStatus,
    RequirementType,
    ValueType,
)
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class Requirement(Base):
    __tablename__ = "requirements"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    display_no: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Three independent attributes -- never merged (constitution II).
    requirement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    authority_status: Mapped[str] = mapped_column(String(24), nullable=False)
    dimension_code: Mapped[str] = mapped_column(String(48), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_requirements_created_by_users"), nullable=False
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["sessions.tenant_id", "sessions.id"],
            name="fk_requirements_session_tenant",
        ),
        UniqueConstraint("tenant_id", "session_id", "display_no", name="uq_requirements_display_no"),
        UniqueConstraint("tenant_id", "id", name="uq_requirements_tenant_id_id"),
        Index("ix_requirements_session_status", "tenant_id", "session_id", "status"),
        Index("ix_requirements_dimension", "tenant_id", "session_id", "dimension_code"),
        enum_check("requirement_type", RequirementType, "requirement_type_allowed"),
        enum_check("status", RequirementStatus, "status_allowed"),
        enum_check("authority_status", AuthorityStatus, "authority_status_allowed"),
        enum_check("dimension_code", DimensionCode, "dimension_code_allowed"),
        CheckConstraint("current_version >= 1", name="current_version_positive"),
    )


class RequirementVersion(Base):
    __tablename__ = "requirement_versions"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requirement_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    scope_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    constraint_type: Mapped[str] = mapped_column(String(16), nullable=False)
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)
    priority_status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="AI_SUGGESTED")
    content_snapshot_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    change_type: Mapped[str] = mapped_column(String(24), nullable=False)
    change_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", name="fk_requirement_versions_source_message"), nullable=True
    )
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_requirement_versions_changed_by_users"), nullable=True
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id"],
            ["requirements.tenant_id", "requirements.id"],
            name="fk_requirement_versions_requirement_tenant",
        ),
        UniqueConstraint("requirement_id", "version_no", name="uq_requirement_versions_no"),
        UniqueConstraint("tenant_id", "requirement_id", "version_no", name="uq_req_versions_tenant_no"),
        enum_check("constraint_type", ConstraintType, "constraint_type_allowed"),
        enum_check("priority_status", PriorityStatus, "priority_status_allowed"),
        CheckConstraint("version_no >= 1", name="version_no_positive"),
        # Handling status and authority status stay separate; priority values are
        # a controlled vocabulary.  "AI_SUGGESTED must stay suggested until
        # confirmed" is enforced by the service + tests, not by this CHECK.
        CheckConstraint(
            "priority IS NULL OR priority IN ('P0','P1','P2','P3')",
            name="priority_value_allowed",
        ),
    )


class RequirementFieldValue(Base):
    __tablename__ = "requirement_field_values"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requirement_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    field_code: Mapped[str] = mapped_column(String(100), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    raw_value_json: Mapped[Any] = mapped_column(JSONB, nullable=True)
    normalized_value_json: Mapped[Any] = mapped_column(JSONB, nullable=True)
    value_type: Mapped[str] = mapped_column(String(16), nullable=False)
    unit_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    constraint_type: Mapped[str] = mapped_column(String(16), nullable=False, server_default="UNDETERMINED")
    scope_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    source_extracted_field_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    field_status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id", "version_no"],
            [
                "requirement_versions.tenant_id",
                "requirement_versions.requirement_id",
                "requirement_versions.version_no",
            ],
            name="fk_req_field_values_version",
        ),
        UniqueConstraint(
            "tenant_id",
            "requirement_id",
            "version_no",
            "field_code",
            "ordinal",
            name="uq_requirement_field_values_ordinal",
        ),
        enum_check("value_type", ValueType, "value_type_allowed"),
        enum_check("constraint_type", ConstraintType, "constraint_type_allowed"),
        enum_check("field_status", FieldStatus, "field_status_allowed"),
        CheckConstraint("ordinal >= 0", name="ordinal_non_negative"),
    )


class RequirementConfirmation(Base):
    __tablename__ = "requirement_confirmations"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requirement_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    confirmed_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_requirement_confirmations_confirmed_by"), nullable=False
    )
    confirmation_method: Mapped[str] = mapped_column(String(24), nullable=False)
    confirmation_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id", "version_no"],
            [
                "requirement_versions.tenant_id",
                "requirement_versions.requirement_id",
                "requirement_versions.version_no",
            ],
            name="fk_requirement_confirmations_version",
        ),
        UniqueConstraint(
            "tenant_id", "requirement_id", "version_no", name="uq_requirement_confirmations_version"
        ),
        enum_check("confirmation_method", ConfirmationMethod, "confirmation_method_allowed"),
    )


class RequirementStatusHistory(Base):
    __tablename__ = "requirement_status_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requirement_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_requirement_status_history_actor"), nullable=True
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id"],
            ["requirements.tenant_id", "requirements.id"],
            name="fk_status_history_requirement_tenant",
        ),
        enum_check("from_status", RequirementStatus, "from_status_allowed"),
        enum_check("to_status", RequirementStatus, "to_status_allowed"),
        enum_check("reason_code", ReasonCode, "reason_code_allowed"),
        enum_check("actor_type", ActorType, "actor_type_allowed"),
    )


class AuthorityVerification(Base):
    __tablename__ = "authority_verifications"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    requirement_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    verifier_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_authority_verifications_verifier"), nullable=False
    )
    verifier_role: Mapped[str] = mapped_column(String(64), nullable=False)
    source_evidence_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    #: Text reference only: title/document_no/version/clause/url (FR-041).
    source_reference_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    scope_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    verification_result: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "requirement_id", "version_no"],
            [
                "requirement_versions.tenant_id",
                "requirement_versions.requirement_id",
                "requirement_versions.version_no",
            ],
            name="fk_authority_verifications_version",
        ),
        enum_check("verification_result", AuthorityStatus, "verification_result_allowed"),
        CheckConstraint(
            "verification_result IN ('SOURCE_PROVIDED','AUTHORIZED_VERIFIED')",
            name="verification_result_settable",
        ),
    )
