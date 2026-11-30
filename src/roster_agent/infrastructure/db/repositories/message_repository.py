"""Message persistence, idempotency and per-session ordering queries."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from roster_agent.domain.enums import MessageProcessingStatus, SenderType
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class MessageRepository(BaseRepository[Message]):
    model = Message

    def by_idempotency(self, tenant_id: uuid.UUID, actor_user_id: uuid.UUID, key: str) -> Message | None:
        stmt = select(Message).where(
            Message.tenant_id == tenant_id,
            Message.actor_user_id == actor_user_id,
            Message.idempotency_key == key,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_for_session(
        self,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        limit: int | None = None,
        cursor: dict | None = None,
    ) -> tuple[list[Message], str | None]:
        stmt = (
            select(Message)
            .where(Message.tenant_id == tenant_id, Message.session_id == session_id)
            .order_by(Message.message_order.asc(), Message.id.asc())
        )
        if cursor and cursor.get("k") is not None and cursor.get("id") is not None:
            stmt = stmt.where(Message.message_order > int(cursor["k"]))
        return self.paginate(
            stmt,
            limit=limit,
            order_column=Message.message_order,
            id_column=Message.id,
            cursor=None,
            cursor_values=lambda row: {"k": row.message_order, "id": str(row.id)},
            descending=False,
        )

    def next_user_message_for_processing(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, input_seq: int
    ) -> Message | None:
        stmt = select(Message).where(
            Message.tenant_id == tenant_id,
            Message.session_id == session_id,
            Message.sender_type == SenderType.USER.value,
            Message.input_seq == input_seq,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def count_unprocessed_before(self, tenant_id: uuid.UUID, session_id: uuid.UUID, input_seq: int) -> int:
        stmt = select(Message).where(
            Message.tenant_id == tenant_id,
            Message.session_id == session_id,
            Message.sender_type == SenderType.USER.value,
            Message.input_seq <= input_seq,
            Message.processing_status.in_(
                [
                    MessageProcessingStatus.RECEIVED.value,
                    MessageProcessingStatus.QUEUED.value,
                    MessageProcessingStatus.PROCESSING.value,
                    MessageProcessingStatus.RETRY_WAIT.value,
                    MessageProcessingStatus.FAILED_FINAL.value,
                ]
            ),
        )
        return len(list(self.session.execute(stmt).scalars()))

    def pending_before(self, tenant_id: uuid.UUID, session_id: uuid.UUID, input_seq: int) -> list[Message]:
        stmt = (
            select(Message)
            .where(
                Message.tenant_id == tenant_id,
                Message.session_id == session_id,
                Message.sender_type == SenderType.USER.value,
                Message.input_seq <= input_seq,
                Message.processing_status.in_(
                    [
                        MessageProcessingStatus.RECEIVED.value,
                        MessageProcessingStatus.QUEUED.value,
                        MessageProcessingStatus.PROCESSING.value,
                        MessageProcessingStatus.RETRY_WAIT.value,
                    ]
                ),
            )
            .order_by(Message.input_seq)
        )
        return list(self.session.execute(stmt).scalars())

    def failed_final_before(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, input_seq: int
    ) -> list[Message]:
        stmt = (
            select(Message)
            .where(
                Message.tenant_id == tenant_id,
                Message.session_id == session_id,
                Message.sender_type == SenderType.USER.value,
                Message.input_seq <= input_seq,
                Message.processing_status == MessageProcessingStatus.FAILED_FINAL.value,
            )
            .order_by(Message.input_seq)
        )
        return list(self.session.execute(stmt).scalars())

    def recent_turns(self, tenant_id: uuid.UUID, session_id: uuid.UUID, *, limit: int) -> list[Message]:
        stmt = (
            select(Message)
            .where(
                Message.tenant_id == tenant_id,
                Message.session_id == session_id,
                Message.processing_status != MessageProcessingStatus.SKIPPED_PROCESSING.value,
            )
            .order_by(Message.message_order.desc())
            .limit(limit)
        )
        rows = list(self.session.execute(stmt).scalars())
        return list(reversed(rows))
