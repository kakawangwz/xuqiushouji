"""Drain a session one USER message at a time (research D-04).

Each message is its own transaction.  The lease is acquired once and validated
(by fencing token) before every commit.  Failures are recorded in a *new*
transaction so no half-written requirement survives.
"""

from __future__ import annotations

import uuid

from apps.worker.celery_app import celery_app
from roster_agent.application.container import build_services
from roster_agent.application.services.agent_orchestrator import ProcessOutcome, ProcessStatus
from roster_agent.application.services.session_lease import LeaseHandle
from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import MessageProcessingStatus
from roster_agent.domain.errors import DomainError
from roster_agent.infrastructure.db.session_factory import session_scope
from roster_agent.infrastructure.llm.prompt_manager import PromptManager
from roster_agent.infrastructure.observability.logging import get_logger
from roster_agent.infrastructure.observability.metrics import (
    record_business,
    record_lease,
    record_worker,
)
from roster_agent.infrastructure.observability.tracing import span

logger = get_logger(__name__)


class _ProcessingFailure(Exception):
    def __init__(self, *, message_id: uuid.UUID, error_code: str, retryable: bool) -> None:
        super().__init__(error_code)
        self.message_id = message_id
        self.error_code = error_code
        self.retryable = retryable


@celery_app.task(name="drain_session", bind=True)
def drain_session(self, tenant_id: str, session_id: str) -> dict[str, str]:
    tid, sid = uuid.UUID(tenant_id), uuid.UUID(session_id)
    settings = get_settings()
    with session_scope(tid) as db:
        services = build_services(db, settings=settings, with_orchestrator=True)
        handle = services.lease_service.acquire(tid, sid, ttl_seconds=settings.session_lease_seconds)
    if handle is None:
        record_lease("busy")
        record_worker("session-drain", "lease_busy")
        logger.info("drain.lease_busy", session_id=session_id)
        return {"status": "lease_busy"}
    record_lease("acquired")

    processed = 0
    try:
        while True:
            try:
                with span(
                    "worker.message",
                    session_id=str(sid),
                    queue="session-drain",
                ) as current:
                    outcome = _process_one(tid, sid, handle, settings)
                    if outcome is not None:
                        current.set_attribute("status", outcome.status.value)
            except _ProcessingFailure as failure:
                with session_scope(tid) as db:
                    services = build_services(db, settings=settings, with_orchestrator=True)
                    prompt = PromptManager().get()
                    orchestrator = services.orchestrator
                    if orchestrator is None:
                        raise RuntimeError("orchestrator not configured for the worker") from None
                    outcome = orchestrator.record_failure(
                        tenant_id=tid,
                        session_id=sid,
                        message_id=failure.message_id,
                        error_code=failure.error_code,
                        retryable=failure.retryable,
                        provider_info=("unknown", "unknown", prompt.version, prompt.content_hash),
                    )
                record_worker("session-drain", outcome.status.value)
                record_business(event_type="message_processed", status=outcome.status.value)
                logger.warning(
                    "drain.message_failed",
                    session_id=session_id,
                    message_id=str(failure.message_id),
                    error_code=failure.error_code,
                    status=outcome.status.value,
                )
                if outcome.status is ProcessStatus.RETRY_WAIT:
                    apply_async_later(tenant_id, session_id, countdown=30)
                break
            if outcome is None:
                break
            record_worker("session-drain", outcome.status.value)
            record_business(event_type="message_processed", status=outcome.status.value)
            processed += 1
            if outcome.status is not ProcessStatus.COMPLETED:
                break
    finally:
        with session_scope(tid) as db:
            build_services(db, settings=settings).lease_service.release(handle)
        record_lease("released")
    return {"status": "drained", "processed": str(processed)}


def _process_one(tid: uuid.UUID, sid: uuid.UUID, handle: LeaseHandle, settings) -> ProcessOutcome | None:
    with session_scope(tid) as db:
        services = build_services(db, settings=settings, with_orchestrator=True)
        session = services.sessions.get(tid, sid)
        if session is None:
            return None
        message = services.messages.next_user_message_for_processing(tid, sid, session.next_process_input_seq)
        if message is None:
            return None
        if message.processing_status == MessageProcessingStatus.SKIPPED_PROCESSING.value:
            session.next_process_input_seq = session.next_process_input_seq + 1
            return ProcessOutcome(status=ProcessStatus.SKIPPED)
        orchestrator = services.orchestrator
        if orchestrator is None:
            raise RuntimeError("orchestrator not configured for the worker")
        try:
            return orchestrator.process_message(
                tenant_id=tid,
                session_id=sid,
                message_id=message.id,
                handle=handle,
            )
        except DomainError as exc:
            retryable = exc.code in {
                "LLM_PROVIDER_ERROR",
                "DOMAIN_VALIDATION_FAILED",
                "PROCESSING_TIMEOUT",
            }
            raise _ProcessingFailure(
                message_id=message.id,
                error_code=exc.code,
                retryable=retryable,
            ) from exc
        except Exception as exc:
            raise _ProcessingFailure(
                message_id=message.id, error_code="PROCESSING_FAILED", retryable=True
            ) from exc


def apply_async_later(tenant_id: str, session_id: str, *, countdown: int) -> None:
    try:
        drain_session.apply_async(args=[tenant_id, session_id], countdown=countdown)
    except Exception:
        logger.warning("drain.requeue_failed", session_id=session_id)
