"""Message table (data-model.md §3.2)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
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
from sqlalchemy.orm import Mapped, mapped_column

from roster_agent.domain.enums import ContentStatus, MessageProcessingStatus, SenderType
from roster_agent.infrastructure.db.base import (
    Base,
    created_at_column,
    enum_check,
    tenant_column,
    uuid_pk,
)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_column()
    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    #: Allocated to USER messages only; assistant/system rows leave it NULL.
    input_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message_order: Mapped[int] = mapped_column(Integer, nullable=False)
    sender_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_messages_actor_user_id_users"), nullable=True
    )
    #: Only redacted text is ever stored (FR-035).
    content_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    content_status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="SAFE")
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="RECEIVED")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["sessions.tenant_id", "sessions.id"],
            name="fk_messages_session_tenant",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_messages_tenant_id_id"),
        UniqueConstraint("session_id", "message_order", name="uq_messages_session_order"),
        Index(
            "uq_messages_user_input_seq",
            "tenant_id",
            "session_id",
            "input_seq",
            unique=True,
            postgresql_where=text("input_seq IS NOT NULL"),
        ),
        Index(
            "uq_messages_idempotency",
            "tenant_id",
            "actor_user_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        enum_check("sender_type", SenderType, "sender_type_allowed"),
        enum_check("content_status", ContentStatus, "content_status_allowed"),
        enum_check("processing_status", MessageProcessingStatus, "processing_status_allowed"),
    )
