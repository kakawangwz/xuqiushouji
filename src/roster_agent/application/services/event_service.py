"""Session event append, replay and wake-up notification.

``session_events`` is the SSE source of truth; ``outbox_events`` guarantees the
publisher can notify other processes after commit; Redis is only a wake-up.
Payloads never contain message text (contracts/sse-events.md §2).
"""

from __future__ import annotations

import uuid
from typing import Any

from roster_agent.infrastructure.db.models.job import OutboxEvent, SessionEvent
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.job_repository import (
    OutboxRepository,
    SessionEventRepository,
)
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository

ALLOWED_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "message.accepted",
        "message.processing",
        "analysis.completed",
        "analysis.corrected",
        "requirement.created",
        "requirement.updated",
        "requirement.confirmed",
        "requirement.withdrawn",
        "authority.verified",
        "conflict.created",
        "conflict.updated",
        "conflict.resolved",
        "question_plan.updated",
        "session.state_changed",
        "agent.message.completed",
        "report.ready",
        "processing.failed",
        "reset_required",
    }
)

_FORBIDDEN_PAYLOAD_KEYS = {"content", "content_redacted", "prompt", "token", "authorization"}

#: ``agent.message.completed`` is the one event that carries the assistant reply
#: text (contracts/sse-events.md §2).  User message bodies never appear here.
_ALLOWED_PAYLOAD_KEYS: dict[str, frozenset[str]] = {
    "agent.message.completed": frozenset({"content"}),
}


class EventService:
    def __init__(
        self,
        *,
        sessions: SessionRepository,
        events: SessionEventRepository,
        outbox: OutboxRepository,
        notifier: Any,
    ) -> None:
        self.sessions = sessions
        self.events = events
        self.outbox = outbox
        self.notifier = notifier

    def emit(self, session: Session, event_type: str, payload: dict[str, Any] | None = None) -> int:
        if event_type not in ALLOWED_EVENT_TYPES:
            raise ValueError(f"Unknown event type {event_type}")
        safe_payload = self._safe(event_type, payload or {})
        seq = self.sessions.allocate_event_seq(session)
        self.events.append(
            SessionEvent(
                tenant_id=session.tenant_id,
                session_id=session.id,
                event_seq=seq,
                event_type=event_type,
                payload_json=safe_payload,
            )
        )
        self.outbox.add(
            OutboxEvent(
                tenant_id=session.tenant_id,
                aggregate_type="SESSION",
                aggregate_id=session.id,
                event_type=event_type,
                payload_json={"event_seq": seq, **safe_payload},
            )
        )
        self.notifier.publish(session.id, seq)
        return seq

    def replay(self, tenant_id: uuid.UUID, session_id: uuid.UUID, last_event_id: int) -> list[SessionEvent]:
        return self.events.after(tenant_id, session_id, last_event_id)

    def latest_seq(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> int:
        return self.events.latest_seq(tenant_id, session_id)

    @staticmethod
    def _safe(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        allowed = _ALLOWED_PAYLOAD_KEYS.get(event_type, frozenset())
        return {
            key: value
            for key, value in payload.items()
            if key.lower() not in _FORBIDDEN_PAYLOAD_KEYS or key.lower() in allowed
        }
