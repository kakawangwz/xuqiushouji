"""Template versions and materialised session question nodes (data-model.md §3.4)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import DimensionCode, QuestionNodeStatus
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    updated_at_column,
    uuid_pk,
)


class QuestionTemplateVersion(Base):
    """Global reference table: published versions are immutable."""

    __tablename__ = "question_template_versions"

    id: Mapped[uuid.UUID] = uuid_pk()
    template_code: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    content_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="PUBLISHED")
    published_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        UniqueConstraint("template_code", "version", name="uq_question_template_versions"),
        CheckConstraint("status IN ('DRAFT','PUBLISHED','RETIRED')", name="status_allowed"),
    )


class SessionQuestionNode(Base):
    __tablename__ = "session_question_nodes"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    template_code: Mapped[str] = mapped_column(String(64), nullable=False)
    template_version: Mapped[str] = mapped_column(String(32), nullable=False)
    question_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dimension_code: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="NOT_STARTED")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    answer_coverage_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    updated_at: Mapped[datetime] = updated_at_column()
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["sessions.tenant_id", "sessions.id"],
            name="fk_session_question_nodes_session_tenant",
        ),
        UniqueConstraint("tenant_id", "session_id", "question_id", name="uq_question_node"),
        enum_check("dimension_code", DimensionCode, "dimension_code_allowed"),
        enum_check("status", QuestionNodeStatus, "status_allowed"),
        CheckConstraint("position >= 0", name="position_non_negative"),
    )
