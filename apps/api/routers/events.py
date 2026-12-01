"""Server-Sent Events: notification channel only (contracts/sse-events.md).

The stream reads facts from ``session_events`` and re-checks authorisation on
every poll so a revoked membership stops receiving events promptly.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Iterator

from fastapi import APIRouter, Header, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.config.settings import get_settings
from roster_agent.domain.errors import Unauthenticated
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.job_repository import SessionEventRepository
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory
from roster_agent.infrastructure.observability.metrics import record_sse

router = APIRouter(tags=["events"])

POLL_SECONDS = 2.0
HEARTBEAT_EVERY = 7  # polls (~14s)
MAX_STREAM_SECONDS = 30 * 60
RESET_WINDOW = 1000


def _open_authorised(request: Request, session_id: uuid.UUID):
    settings = get_settings()
    token = ""
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
    elif request.cookies.get("roster_session"):
        token = request.cookies["roster_session"]
    if not token:
        raise Unauthenticated("Authentication required")
    db = get_session_factory()()
    auth = AuthService(settings, _references(db))
    identity = auth.identity_from_token(token)
    db.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(identity.tenant_id)},
    )
    principal = auth.principal_for(identity)
    session = SessionRepository(db).get(principal.tenant_id, session_id)
    if session is None:
        db.close()
        raise Unauthenticated("Session not found")
    try:
        AuthorizationService().ensure_can_read(principal, session)
    except Exception:
        db.close()
        raise
    return db, principal, session


def _references(db):
    from roster_agent.infrastructure.db.repositories.reference_repository import (
        ReferenceRepository,
    )

    return ReferenceRepository(db)


@router.get("/sessions/{session_id}/events")
def stream_events(
    session_id: uuid.UUID,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    db, _principal, _session = _open_authorised(request, session_id)
    db.close()
    try:
        cursor = int(last_event_id) if last_event_id else 0
    except ValueError:
        cursor = 0

    def generator() -> Iterator[str]:
        nonlocal cursor
        record_sse("connected")
        started = time.monotonic()
        polls = 0
        while time.monotonic() - started < MAX_STREAM_SECONDS:
            polls += 1
            db = get_session_factory()()
            try:
                settings = get_settings()
                auth = AuthService(settings, _references(db))
                # Re-resolve the principal to pick up revoked access.
                token = ""
                header = request.headers.get("Authorization", "")
                if header.lower().startswith("bearer "):
                    token = header[7:].strip()
                elif request.cookies.get("roster_session"):
                    token = request.cookies["roster_session"]
                identity = auth.identity_from_token(token)
                db.execute(
                    text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                    {"tenant_id": str(identity.tenant_id)},
                )
                current = auth.principal_for(identity)
                session_row = SessionRepository(db).get(current.tenant_id, session_id)
                if session_row is None:
                    return
                events_repo = SessionEventRepository(db)
                latest = events_repo.latest_seq(current.tenant_id, session_id)
                if cursor and latest - cursor > RESET_WINDOW:
                    record_sse("reset")
                    payload = {"reason": "EVENT_WINDOW_EXPIRED", "latest_event_seq": latest}
                    yield f"id: {latest}\nevent: reset_required\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    cursor = latest
                    continue
                events = events_repo.after(current.tenant_id, session_id, cursor)
                if events:
                    record_sse("replayed", len(events))
                for event in events:
                    cursor = event.event_seq
                    data = json.dumps(event.payload_json, ensure_ascii=False)
                    yield f"id: {event.event_seq}\nevent: {event.event_type}\ndata: {data}\n\n"
                db.commit()
            except Unauthenticated:
                return
            finally:
                db.close()
            if polls % HEARTBEAT_EVERY == 0:
                yield ": keep-alive\n\n"
            time.sleep(POLL_SECONDS)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
