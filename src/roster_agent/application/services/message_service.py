"""Message intake (US1, FR-006, FR-035).

Order is fixed: authenticate -> authorise -> validate -> DLP -> persist.
A DLP-blocked message never creates a row, never reaches the model and never
appears in ordinary logs.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from roster_agent.application.dto.api_models import (
    MessageAcceptedResponse,
    MessageDto,
    MessageListResponse,
)
from roster_agent.application.ports import TaskDispatcher
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.presenters import message_dto
from roster_agent.domain.enums import (
    ContentStatus,
    MessageProcessingStatus,
    SenderType,
    SessionStatus,
)
from roster_agent.domain.errors import DomainError, ResourceNotFound
from roster_agent.domain.session.policies import SessionEvent, ensure_can_accept_message, resolve_transition
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.job import ProcessingJob
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.repositories.base import decode_cursor
from roster_agent.infrastructure.db.repositories.job_repository import JobRepository
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository
from roster_agent.infrastructure.privacy.dlp import DLPGuard


class MessageService:
    def __init__(
        self,
        *,
        sessions: SessionRepository,
        messages: MessageRepository,
        jobs: JobRepository,
        events: EventService,
        audit: AuditService,
        authz: AuthorizationService,
        dlp: DLPGuard,
        dispatcher: TaskDispatcher,
        max_chars: int = 2000,
    ) -> None:
        self.sessions = sessions
        self.messages = messages
        self.jobs = jobs
        self.events = events
        self.audit = audit
        self.authz = authz
        self.dlp = dlp
        self.dispatcher = dispatcher
        self.max_chars = max_chars

    def send(
        self,
        principal: Principal,
        session_id: uuid.UUID,
        *,
        content: str,
        idempotency_key: str,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> tuple[MessageAcceptedResponse, bool]:
        session = self.sessions.get(principal.tenant_id, session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_write(principal, session)
        if len(content) > self.max_chars:
            raise DomainError(
                "Message exceeds the maximum length",
                details={"code": "MESSAGE_TOO_LARGE", "max_chars": self.max_chars},
            )

        # DLP happens before the lock and before any persistence.
        scan = self.dlp.enforce(content)
        session = self.sessions.lock_or_raise(principal.tenant_id, session_id)
        ensure_can_accept_message(SessionStatus(session.status))

        existing = self.messages.by_idempotency(principal.tenant_id, principal.user_id, idempotency_key)
        if existing is not None:
            return self._accepted(existing), False

        input_seq, message_order = self.sessions.allocate_user_input(session)
        message = Message(
            tenant_id=principal.tenant_id,
            session_id=session.id,
            input_seq=input_seq,
            message_order=message_order,
            sender_type=SenderType.USER.value,
            actor_user_id=principal.user_id,
            content_redacted=scan.redacted_text,
            content_status=(ContentStatus.REDACTED.value if scan.was_redacted else ContentStatus.SAFE.value),
            processing_status=MessageProcessingStatus.QUEUED.value,
            idempotency_key=idempotency_key,
            accepted_at=datetime.now(UTC),
        )
        self.messages.session.add(message)
        self.messages.session.flush()
        self.jobs.add_job(
            ProcessingJob(
                tenant_id=principal.tenant_id,
                session_id=session.id,
                message_id=message.id,
                job_type="DRAIN_SESSION",
                status="QUEUED",
            )
        )
        if SessionStatus(session.status) is SessionStatus.INIT:
            new_status = resolve_transition(SessionStatus.INIT, SessionEvent.SCOPE_IDENTIFIED)
            session.status = new_status.value
            self.sessions.bump_revision(session)
            self.events.emit(
                session,
                "session.state_changed",
                {
                    "old_state": SessionStatus.INIT.value,
                    "new_state": new_status.value,
                    "session_revision": session.revision,
                },
            )
        self.sessions.touch(session)
        self.events.emit(
            session,
            "message.accepted",
            {
                "message_id": str(message.id),
                "message_seq": input_seq,
                "processing_status": message.processing_status,
            },
        )
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="message.accepted",
            resource_type="MESSAGE",
            resource_id=message.id,
            request_id=request_id,
            source_ip=source_ip,
            after={
                "input_seq": input_seq,
                "content_status": message.content_status,
                "dlp_categories": [c.value for c in scan.redacted_categories],
                "dlp_ruleset_version": scan.ruleset_version,
            },
        )
        self.dispatcher.enqueue_drain(session.tenant_id, session.id)
        return self._accepted(message), True

    @staticmethod
    def _accepted(message: Message) -> MessageAcceptedResponse:
        return MessageAcceptedResponse(
            message_id=str(message.id),
            session_id=str(message.session_id),
            input_seq=int(message.input_seq or 0),
            processing_status=message.processing_status,
            accepted_at=message.accepted_at,
            events_url=f"/api/v1/sessions/{message.session_id}/events",
        )

    def list(
        self,
        principal: Principal,
        session_id: uuid.UUID,
        *,
        cursor: str | None,
        limit: int | None,
    ) -> MessageListResponse:
        session = self.sessions.get(principal.tenant_id, session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        rows, next_cursor = self.messages.list_for_session(
            principal.tenant_id, session_id, limit=limit, cursor=decode_cursor(cursor)
        )
        return MessageListResponse(items=[message_dto(row) for row in rows], next_cursor=next_cursor)

    def get(self, principal: Principal, message_id: uuid.UUID) -> MessageDto:
        message = self.messages.get(principal.tenant_id, message_id)
        if message is None:
            raise ResourceNotFound("Message not found")
        session = self.sessions.get(principal.tenant_id, message.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        return message_dto(message)

    # -- recovery actions (no LLM involved) ----------------------------------
    def retry(self, principal: Principal, message_id: uuid.UUID) -> MessageDto:
        message = self.messages.get(principal.tenant_id, message_id)
        if message is None:
            raise ResourceNotFound("Message not found")
        session = self.sessions.lock_or_raise(principal.tenant_id, message.session_id)
        self.authz.ensure_can_write(principal, session)
        if message.processing_status != MessageProcessingStatus.FAILED_FINAL.value:
            raise DomainError("Only FAILED_FINAL messages can be retried")
        message.processing_status = MessageProcessingStatus.QUEUED.value
        message.error_code = None
        job = self.jobs.by_message_and_type(principal.tenant_id, message_id, "DRAIN_SESSION")
        if job is not None:
            job.status = "QUEUED"
            job.next_retry_at = None
        if session.processing_blocked_message_id == message.id:
            session.processing_blocked_message_id = None
            session.processing_block_reason = None
        self.messages.session.flush()
        self.events.emit(
            session,
            "message.processing",
            {"message_id": str(message.id), "stage": MessageProcessingStatus.QUEUED.value},
        )
        self.dispatcher.enqueue_drain(session.tenant_id, session.id)
        return message_dto(message)

    def skip_processing(self, principal: Principal, message_id: uuid.UUID) -> MessageDto:
        message = self.messages.get(principal.tenant_id, message_id)
        if message is None:
            raise ResourceNotFound("Message not found")
        session = self.sessions.lock_or_raise(principal.tenant_id, message.session_id)
        self.authz.ensure_can_write(principal, session)
        if message.processing_status not in {
            MessageProcessingStatus.FAILED_FINAL.value,
            MessageProcessingStatus.RETRY_WAIT.value,
        }:
            raise DomainError("Only a failed message can be skipped")
        message.processing_status = MessageProcessingStatus.SKIPPED_PROCESSING.value
        message.processed_at = datetime.now(UTC)
        job = self.jobs.by_message_and_type(principal.tenant_id, message_id, "DRAIN_SESSION")
        if job is not None:
            job.status = "CANCELLED"
        if message.input_seq == session.next_process_input_seq:
            session.next_process_input_seq = session.next_process_input_seq + 1
        session.processing_blocked_message_id = None
        session.processing_block_reason = None
        self.sessions.touch(session)
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="message.skipped_processing",
            resource_type="MESSAGE",
            resource_id=message.id,
        )
        self.dispatcher.enqueue_drain(session.tenant_id, session.id)
        return message_dto(message)
