"""Session persistence and sequence allocation.

All sequence allocation happens while the session row is locked (``FOR UPDATE``),
which is what makes per-session serialisation real; a separate in-process lock
would not survive multiple workers.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class SessionRepository(BaseRepository[Session]):
    model = Session

    def lock(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> Session | None:
        stmt = (
            select(Session)
            .where(Session.tenant_id == tenant_id, Session.id == session_id)
            .with_for_update()
            # Refresh an instance already in the identity map: a previous plain
            # SELECT (e.g. authorization) must not leak stale sequence counters
            # into the locked transaction.
            .execution_options(populate_existing=True)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def lock_or_raise(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> Session:
        session = self.lock(tenant_id, session_id)
        if session is None:
            from roster_agent.domain.errors import ResourceNotFound

            raise ResourceNotFound("Session not found")
        return session

    def by_idempotency(self, tenant_id: uuid.UUID, created_by: uuid.UUID, key: str) -> Session | None:
        stmt = select(Session).where(
            Session.tenant_id == tenant_id,
            Session.created_by == created_by,
            Session.idempotency_key == key,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_for_tenant(
        self,
        tenant_id: uuid.UUID,
        *,
        limit: int | None = None,
        cursor: dict | None = None,
        statuses: tuple[str, ...] | None = None,
    ) -> tuple[list[Session], str | None]:
        stmt = select(Session).where(Session.tenant_id == tenant_id)
        if statuses:
            stmt = stmt.where(Session.status.in_(statuses))
        stmt = stmt.order_by(Session.updated_at.desc(), Session.id.desc())
        return self.paginate(
            stmt,
            limit=limit,
            order_column=Session.updated_at,
            id_column=Session.id,
            cursor=cursor,
            cursor_values=lambda row: {"k": row.updated_at.isoformat(), "id": str(row.id)},
        )

    # -- sequence allocators -------------------------------------------------
    def allocate_user_input(self, session: Session) -> tuple[int, int]:
        """Allocate ``(input_seq, message_order)`` for a USER message."""
        input_seq = session.next_input_seq
        message_order = session.next_message_order
        session.next_input_seq = input_seq + 1
        session.next_message_order = message_order + 1
        self.session.flush()
        return input_seq, message_order

    def allocate_message_order(self, session: Session) -> int:
        order = session.next_message_order
        session.next_message_order = order + 1
        self.session.flush()
        return order

    def allocate_event_seq(self, session: Session) -> int:
        seq = session.next_event_seq
        session.next_event_seq = seq + 1
        self.session.flush()
        return seq

    def bump_revision(self, session: Session) -> int:
        session.revision = session.revision + 1
        self.session.flush()
        return session.revision

    def bump_question_plan_revision(self, session: Session) -> int:
        session.question_plan_revision = session.question_plan_revision + 1
        self.session.flush()
        return session.question_plan_revision

    def mark_closed(self, session: Session) -> None:
        session.status = "CLOSED"
        session.closed_at = datetime.now(UTC)
        self.session.flush()

    def touch(self, session: Session) -> None:
        session.updated_at = datetime.now(UTC)
        self.session.flush()
