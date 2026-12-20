"""Session lifecycle, scenario parameters, controls and restore (US1/US4/US7)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from roster_agent.application.dto.api_models import (
    SessionControlRequest,
    SessionCreatedResponse,
    SessionDetail,
    SessionListResponse,
    SessionSummary,
)
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.presenters import (
    message_dto,
    session_detail,
    session_summary,
)
from roster_agent.application.services.question_plan_service import QuestionPlanService
from roster_agent.domain.enums import (
    RequirementStatus,
    RoleCode,
    ScenarioType,
    SessionControlCommand,
    SessionStatus,
)
from roster_agent.domain.errors import (
    DomainError,
    ResourceNotFound,
    SessionClosed,
    VersionConflict,
)
from roster_agent.domain.question_plan.planner import allowed_dimensions_for_scenario
from roster_agent.domain.session.policies import (
    SessionEvent,
    resolve_transition,
)
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.base import decode_cursor
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.question_plan_repository import (
    QuestionNodeRepository,
)
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.repositories.report_repository import ReportRepository
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository


class SessionService:
    def __init__(
        self,
        *,
        sessions: SessionRepository,
        references: ReferenceRepository,
        messages: MessageRepository,
        requirements: RequirementRepository,
        reports: ReportRepository,
        nodes: QuestionNodeRepository,
        question_plans: QuestionPlanService,
        events: EventService,
        audit: AuditService,
        authz: AuthorizationService,
    ) -> None:
        self.sessions = sessions
        self.references = references
        self.messages = messages
        self.requirements = requirements
        self.reports = reports
        self.nodes = nodes
        self.question_plans = question_plans
        self.events = events
        self.audit = audit
        self.authz = authz

    # -- create --------------------------------------------------------------
    def create(
        self,
        principal: Principal,
        *,
        title: str,
        template_code: str,
        scenario_type: ScenarioType,
        declared_business_role: str | None,
        scope: dict[str, Any],
        idempotency_key: str | None,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> SessionCreatedResponse:
        self.authz.ensure_can_create_session(principal)
        self.authz.ensure_can_write_scope(principal, scope)
        if idempotency_key:
            existing = self.sessions.by_idempotency(principal.tenant_id, principal.user_id, idempotency_key)
            if existing is not None:
                return self._created_response(existing)
        template = self.references.latest_template(template_code)
        if template is None:
            template = self.references.template(template_code, "2.0.0")
        if template is None:
            raise DomainError("Template is not seeded", details={"template_code": template_code})
        session = Session(
            tenant_id=principal.tenant_id,
            created_by=principal.user_id,
            title=title,
            scenario_type=scenario_type.value,
            template_code=template.template_code,
            template_version=template.version,
            declared_business_role=declared_business_role,
            scope_json=scope,
            status=SessionStatus.INIT.value,
            revision=1,
            question_plan_revision=1,
            next_input_seq=1,
            next_process_input_seq=1,
            next_message_order=1,
            next_event_seq=1,
            idempotency_key=idempotency_key,
        )
        self.sessions.add(session)
        allowed = allowed_dimensions_for_scenario(scenario_type.value)
        self.question_plans.materialize(session, template.content_json, allowed_dimensions=allowed)
        self.events.emit(
            session,
            "session.state_changed",
            {
                "old_state": "NONE",
                "new_state": SessionStatus.INIT.value,
                "session_revision": session.revision,
            },
        )
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="session.created",
            resource_type="SESSION",
            resource_id=session.id,
            request_id=request_id,
            source_ip=source_ip,
            after={"scenario_type": scenario_type.value, "template_version": template.version},
        )
        return self._created_response(session)

    @staticmethod
    def _created_response(session: Session) -> SessionCreatedResponse:
        return SessionCreatedResponse(
            session_id=str(session.id),
            status=session.status,  # type: ignore[arg-type]
            template_code=session.template_code,
            template_version=session.template_version,
            scenario_type=session.scenario_type,  # type: ignore[arg-type]
            revision=session.revision,
            created_at=session.created_at,
        )

    # -- read ----------------------------------------------------------------
    def list(self, principal: Principal, *, cursor: str | None, limit: int | None) -> SessionListResponse:
        rows, next_cursor = self.sessions.list_for_tenant(
            principal.tenant_id, limit=limit, cursor=decode_cursor(cursor)
        )
        items: list[SessionSummary] = []
        for row in rows:
            try:
                self.authz.ensure_can_read(principal, row)
            except DomainError:
                continue
            latest = self.reports.latest_snapshot(row.tenant_id, row.id)
            items.append(
                session_summary(row, latest_report_version=latest.report_version if latest else None)
            )
        return SessionListResponse(items=items, next_cursor=next_cursor)

    def detail(self, principal: Principal, session_id: uuid.UUID) -> SessionDetail:
        session = self._load_authorized(principal, session_id)
        latest = self.reports.latest_snapshot(session.tenant_id, session.id)
        return session_detail(session, latest_report_version=latest.report_version if latest else None)

    def emergency_detail(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> dict[str, Any]:
        """Read-only snapshot for an approved emergency access (T159)."""
        session = self.sessions.get(tenant_id, session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        messages = self.messages.list_for_session(tenant_id, session.id, limit=100)[0]
        latest = self.reports.latest_snapshot(tenant_id, session.id)
        detail = session_detail(session, latest_report_version=latest.report_version if latest else None)
        return {
            "session": detail.model_dump(mode="json"),
            "messages": [message_dto(message).model_dump(mode="json") for message in messages],
        }

    def _load_authorized(self, principal: Principal, session_id: uuid.UUID) -> Session:
        session = self.sessions.get(principal.tenant_id, session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        return session

    # -- controls ------------------------------------------------------------
    def control(
        self,
        principal: Principal,
        session_id: uuid.UUID,
        request: SessionControlRequest,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> SessionDetail:
        session = self.sessions.lock_or_raise(principal.tenant_id, session_id)
        self.authz.ensure_can_read(principal, session)
        if request.expected_session_revision is not None and (
            request.expected_session_revision != session.revision
        ):
            raise VersionConflict(
                "Session revision is stale",
                details={
                    "expected": request.expected_session_revision,
                    "actual": session.revision,
                },
            )
        old_status = SessionStatus(session.status)
        event = self._event_for(principal, old_status, request.command)
        has_open_clarifications = any(
            row.status == RequirementStatus.TO_CLARIFY.value
            for row in self.requirements.list_for_session(session.tenant_id, session.id)
        )
        new_status = resolve_transition(old_status, event, has_open_clarifications=has_open_clarifications)
        session.status = new_status.value
        if new_status is SessionStatus.CLOSED:
            session.closed_at = datetime.now(UTC)
        if old_status is SessionStatus.CLOSED and event is SessionEvent.REOPEN:
            self.audit.record(
                tenant_id=principal.tenant_id,
                actor_user_id=principal.user_id,
                action="session.reopened",
                resource_type="SESSION",
                resource_id=session.id,
                request_id=request_id,
                source_ip=source_ip,
            )
        self.sessions.touch(session)
        revision = self.sessions.bump_revision(session)
        self.events.emit(
            session,
            "session.state_changed",
            {
                "old_state": old_status.value,
                "new_state": new_status.value,
                "session_revision": revision,
                "reason": request.reason,
            },
        )
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="session.control",
            resource_type="SESSION",
            resource_id=session.id,
            request_id=request_id,
            source_ip=source_ip,
            before={"status": old_status.value},
            after={"status": new_status.value, "command": request.command.value},
        )
        latest = self.reports.latest_snapshot(session.tenant_id, session.id)
        return session_detail(session, latest_report_version=latest.report_version if latest else None)

    @staticmethod
    def _event_for(
        principal: Principal, current: SessionStatus, command: SessionControlCommand
    ) -> SessionEvent:
        if current is SessionStatus.CLOSED:
            if command is SessionControlCommand.RESUME:
                if not principal.has_role(RoleCode.PROJECT_EDITOR, RoleCode.TENANT_ADMIN):
                    raise SessionClosed("Reopening a closed session requires an authorised role")
                return SessionEvent.REOPEN
            raise SessionClosed("Session is closed")
        if current is SessionStatus.LISTENING and command is SessionControlCommand.RESUME:
            # The state machine leaves LISTENING through STOP_LISTENING; RESUME
            # is only valid from PAUSED.  Both are exposed as the same control.
            return SessionEvent.STOP_LISTENING
        return {
            SessionControlCommand.LISTEN: SessionEvent.START_LISTENING,
            SessionControlCommand.PAUSE: SessionEvent.PAUSE,
            SessionControlCommand.RESUME: SessionEvent.RESUME,
            SessionControlCommand.REVIEW: SessionEvent.REQUEST_REVIEW,
            SessionControlCommand.CLOSE: SessionEvent.CLOSE,
        }[command]

    # -- restore -------------------------------------------------------------
