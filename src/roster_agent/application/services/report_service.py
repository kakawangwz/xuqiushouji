"""Snapshot reports: request, generate, read (US6, FR-028~FR-033).

Generation happens in a worker transaction with ``REPEATABLE READ`` so the
snapshot corresponds to exactly one ``session_revision``.  No LLM is involved.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from roster_agent.application.dto.api_models import (
    ReportDetail,
    ReportMarkdownResponse,
    ReportRequestResponse,
    ReportSummary,
)
from roster_agent.application.ports import TaskDispatcher
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.presenters import report_summary
from roster_agent.domain.catalog import get_catalog
from roster_agent.domain.enums import (
    AuthorityStatus,
    ConflictStatus,
    ConflictType,
    DimensionCode,
    FollowUpStatus,
    FollowUpType,
    ImpactLevel,
    PriorityStatus,
    ReportRequestStatus,
    ReportType,
    RequirementStatus,
    RequirementType,
    SessionStatus,
)
from roster_agent.domain.errors import ResourceNotFound
from roster_agent.domain.report.builder import (
    QuestionPlanView,
    ReportConflictView,
    ReportEvidenceView,
    ReportFieldChangeView,
    ReportFieldView,
    ReportFollowUpView,
    ReportInput,
    ReportRequirementView,
    UnprocessedInputView,
    build_report,
    content_hash,
    snapshot_hash,
)
from roster_agent.domain.session.policies import SessionEvent, resolve_transition
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.evidence import Evidence
from roster_agent.infrastructure.db.models.report import ReportRequest, ReportSnapshot
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.conflict_repository import ConflictRepository
from roster_agent.infrastructure.db.repositories.evidence_repository import (
    EvidenceRepository,
    FollowUpRepository,
)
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
from roster_agent.infrastructure.report.renderer import ReportRenderer


class ReportService:
    def __init__(
        self,
        *,
        sessions: SessionRepository,
        messages: MessageRepository,
        requirements: RequirementRepository,
        analyses: AnalysisRepository,
        evidences: EvidenceRepository,
        follow_ups: FollowUpRepository,
        conflicts: ConflictRepository,
        nodes: QuestionNodeRepository,
        reports: ReportRepository,
        references: ReferenceRepository,
        events: EventService,
        audit: AuditService,
        authz: AuthorizationService,
        renderer: ReportRenderer,
        dispatcher: TaskDispatcher,
    ) -> None:
        self.sessions = sessions
        self.messages = messages
        self.requirements = requirements
        self.analyses = analyses
        self.evidences = evidences
        self.follow_ups = follow_ups
        self.conflicts = conflicts
        self.nodes = nodes
        self.reports = reports
        self.references = references
        self.events = events
        self.audit = audit
        self.authz = authz
        self.renderer = renderer
        self.dispatcher = dispatcher

    # -- request -------------------------------------------------------------
    def request(
        self,
        principal: Principal,
        session_id: uuid.UUID,
        *,
        report_type: ReportType,
        requested_after_input_seq: int | None,
        idempotency_key: str,
        request_id: str | None = None,
    ) -> ReportRequestResponse:
        session = self.sessions.lock_or_raise(principal.tenant_id, session_id)
        self.authz.ensure_can_generate_report(principal, session)
        existing = self.reports.request_by_idempotency(principal.tenant_id, session_id, idempotency_key)
        if existing is not None:
            return self._request_response(existing)
        barrier = requested_after_input_seq
        if barrier is None:
            barrier = session.next_input_seq - 1
        if barrier < 0:
            barrier = 0
        request = ReportRequest(
            tenant_id=principal.tenant_id,
            session_id=session.id,
            requested_by=principal.user_id,
            report_type=report_type.value,
            requested_after_input_seq=barrier,
            idempotency_key=idempotency_key,
            status=ReportRequestStatus.QUEUED.value,
        )
        self.reports.add_request(request)
        self.dispatcher.enqueue_report(principal.tenant_id, request.id)
        return self._request_response(request)

    @staticmethod
    def _request_response(row: ReportRequest) -> ReportRequestResponse:
        return ReportRequestResponse(
            report_request_id=str(row.id),
            session_id=str(row.session_id),
            report_type=row.report_type,  # type: ignore[arg-type]
            status=row.status,
            error_code=row.error_code,
            requested_after_input_seq=row.requested_after_input_seq,
            created_at=row.created_at,
        )

    def get_request(self, principal: Principal, request_id: uuid.UUID) -> ReportRequestResponse:
        request = self.reports.get(principal.tenant_id, request_id)
        if request is None:
            raise ResourceNotFound("Report request not found")
        session = self.sessions.get(principal.tenant_id, request.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        return self._request_response(request)

    # -- generation (worker) -------------------------------------------------
    def generate(self, tenant_id: uuid.UUID, request_id: uuid.UUID) -> ReportSnapshot:
        request = self.reports.get(tenant_id, request_id)
        if request is None:
            raise ResourceNotFound("Report request not found")
        if request.status == ReportRequestStatus.SUCCEEDED.value:
            existing = (
                self.reports.snapshot(tenant_id, request.report_snapshot_id)
                if request.report_snapshot_id
                else None
            )
            if existing is not None:
                return existing
        session = self.sessions.get(tenant_id, request.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        request.status = ReportRequestStatus.GENERATING.value
        self.reports.session.flush()

        report_type = ReportType(request.report_type)
        report_version = self.reports.next_report_version(tenant_id, session.id, report_type.value)
        previous = self.reports.latest_snapshot(tenant_id, session.id, report_type.value)
        generated_by = self.references.user(request.requested_by)
        report_input = self._build_input(
            session=session,
            request=request,
            report_type=report_type,
            report_version=report_version,
            previous_created_at=previous.created_at if previous else None,
            previous_snapshot_revision=previous.snapshot_revision if previous else None,
            previous_snapshot_json=previous.snapshot_json if previous else None,
            generated_by_display=generated_by.display_name if generated_by else "",
        )
        document = build_report(report_input)
        markdown = self.renderer.render(document)
        snapshot = ReportSnapshot(
            tenant_id=tenant_id,
            session_id=session.id,
            report_type=report_type.value,
            report_version=report_version,
            snapshot_revision=session.revision,
            snapshot_json=document.snapshot,
            snapshot_hash=snapshot_hash(document),
            content_md=markdown,
            content_hash=content_hash(markdown),
            status="READY",
            generated_by=request.requested_by,
        )
        self.reports.add_snapshot(snapshot)
        request.status = ReportRequestStatus.SUCCEEDED.value
        request.report_snapshot_id = snapshot.id
        current = SessionStatus(session.status)
        if current in {
            SessionStatus.COLLECTING,
            SessionStatus.REVIEWING,
            SessionStatus.CLARIFYING,
            SessionStatus.LISTENING,
        }:
            new_status = resolve_transition(current, SessionEvent.REPORT_GENERATED)
            session.status = new_status.value
            self.sessions.bump_revision(session)
        self.sessions.touch(session)
        self.events.emit(
            session,
            "report.ready",
            {
                "report_id": str(snapshot.id),
                "report_version": report_version,
                "snapshot_revision": snapshot.snapshot_revision,
            },
        )
        self.audit.record(
            tenant_id=tenant_id,
            actor_user_id=request.requested_by,
            action="report.generated",
            resource_type="REPORT",
            resource_id=snapshot.id,
            after={
                "report_type": report_type.value,
                "report_version": report_version,
                "snapshot_hash": snapshot.snapshot_hash,
                "content_hash": snapshot.content_hash,
                "unresolved_total": document.unresolved["unresolved_total"],
            },
        )
        return snapshot

    def _build_input(
        self,
        *,
        session: Session,
        request: ReportRequest,
        report_type: ReportType,
        report_version: int,
        previous_created_at: datetime | None,
        previous_snapshot_revision: int | None,
        previous_snapshot_json: dict | None,
        generated_by_display: str,
    ) -> ReportInput:
        catalog = get_catalog()
        previous_versions: dict[str, int] = {}
        if report_type is ReportType.CHANGE and previous_snapshot_json:
            for item in previous_snapshot_json.get("requirements", []):
                if (
                    isinstance(item, dict)
                    and item.get("requirement_id") is not None
                    and item.get("version_no") is not None
                ):
                    previous_versions[str(item["requirement_id"])] = int(item["version_no"])
        requirements = []
        for requirement in self.requirements.list_for_session(session.tenant_id, session.id):
            version = self.requirements.current_version(session.tenant_id, requirement.id)
            if version is None:
                continue
            current_status = RequirementStatus(requirement.status)
            previous_no = previous_versions.get(str(requirement.id))
            if report_type is ReportType.CHANGE:
                # FR-028: only confirmed/to-confirm items that changed since the
                # previous same-type report (or since session start).
                if current_status not in {
                    RequirementStatus.CONFIRMED,
                    RequirementStatus.TO_CONFIRM,
                }:
                    continue
                if previous_no is not None and previous_no == version.version_no:
                    continue
            fields = self.requirements.field_values(session.tenant_id, requirement.id, version.version_no)
            evidences = self.evidences.list_for_requirement(session.tenant_id, requirement.id)
            changed_fields: tuple[ReportFieldChangeView, ...] = ()
            change_type: str | None = None
            if report_type is ReportType.CHANGE:
                if previous_no is None:
                    change_type = "CREATED"
                else:
                    change_type = "UPDATED"
                    changed_fields = self._changed_fields(
                        session.tenant_id,
                        requirement.id,
                        previous_no,
                        version.version_no,
                    )
            requirements.append(
                ReportRequirementView(
                    requirement_id=str(requirement.id),
                    display_no=requirement.display_no,
                    title=version.title,
                    description=version.description,
                    requirement_type=RequirementType(requirement.requirement_type),
                    dimension_code=DimensionCode(requirement.dimension_code),
                    status=RequirementStatus(requirement.status),
                    authority_status=AuthorityStatus(requirement.authority_status),
                    constraint_type=version.constraint_type,
                    priority=version.priority,
                    priority_status=(
                        PriorityStatus(version.priority_status) if version.priority_status else None
                    ),
                    version_no=version.version_no,
                    scope=version.scope_json or {},
                    fields=tuple(
                        ReportFieldView(
                            field_code=f.field_code,
                            label_zh=(
                                catalog.get(f.field_code).label_zh
                                if f.field_code in catalog
                                else f.field_code
                            ),
                            value=f.normalized_value_json,
                            unit_code=f.unit_code,
                            scope=f.scope_json or {},
                            constraint_type=f.constraint_type,
                            field_status=f.field_status,
                            critical=(
                                catalog.get(f.field_code).critical if f.field_code in catalog else False
                            ),
                        )
                        for f in fields
                    ),
                    evidences=tuple(
                        ReportEvidenceView(
                            evidence_type=e.evidence_type,
                            quote_redacted=e.quote_redacted,
                            source_message_id=str(e.source_message_id) if e.source_message_id else None,
                            source_start_utf16=e.source_start_utf16,
                            source_end_utf16=e.source_end_utf16,
                        )
                        for e in evidences
                    ),
                    updated_at=requirement.updated_at,
                    risk_flags=self._risk_flags(session.tenant_id, evidences),
                    previous_version_no=previous_no if report_type is ReportType.CHANGE else None,
                    change_type=change_type,
                    changed_fields=changed_fields,
                )
            )
        conflict_views = []
        for conflict in self.conflicts.list_for_session(session.tenant_id, session.id):
            links = self.conflicts.links_for(session.tenant_id, conflict.id)
            display_nos = []
            for link in links:
                requirement = self.requirements.get(session.tenant_id, link.requirement_id)
                if requirement is not None:
                    display_nos.append(requirement.display_no)
            if (
                report_type is ReportType.CHANGE
                and previous_created_at is not None
                and conflict.updated_at <= previous_created_at
            ):
                # FR-028: a change report only carries conflicts that changed
                # (created or resolved) since the previous same-type snapshot.
                continue
            conflict_views.append(
                ReportConflictView(
                    conflict_id=str(conflict.id),
                    conflict_type=ConflictType(conflict.conflict_type),
                    impact_level=ImpactLevel(conflict.impact_level),
                    status=ConflictStatus(conflict.status),
                    description=conflict.description,
                    requirement_display_nos=tuple(display_nos),
                    resolution_summary=conflict.resolution_summary,
                )
            )
        follow_up_views = []
        for row in self.follow_ups.list_for_session(session.tenant_id, session.id):
            if report_type is ReportType.CHANGE:
                if previous_created_at is not None and row.updated_at <= previous_created_at:
                    # FR-028: unchanged follow-ups are not repeated in a change report.
                    continue
                if previous_created_at is None and row.status == FollowUpStatus.CANCELLED.value:
                    continue
            elif row.status == FollowUpStatus.CANCELLED.value:
                continue
            follow_up_views.append(
                ReportFollowUpView(
                    follow_up_id=str(row.id),
                    follow_up_type=FollowUpType(row.follow_up_type),
                    todo=row.todo,
                    status=FollowUpStatus(row.status),
                    responsible_role=row.responsible_role,
                    dependency_material=row.dependency_material,
                )
            )
        unprocessed = [
            UnprocessedInputView(
                message_id=str(message.id),
                input_seq=int(message.input_seq or 0),
                processing_status=message.processing_status,
                error_code=message.error_code,
            )
            for message in (
                self.messages.pending_before(session.tenant_id, session.id, request.requested_after_input_seq)
                + self.messages.failed_final_before(
                    session.tenant_id, session.id, request.requested_after_input_seq
                )
            )
        ]
        nodes = self.nodes.list_for_session(session.tenant_id, session.id)
        return ReportInput(
            session_id=str(session.id),
            session_title=session.title,
            scenario_type=session.scenario_type,
            session_revision=session.revision,
            report_type=report_type.value,
            report_version=report_version,
            generated_at=datetime.now(UTC),
            generated_by=str(request.requested_by),
            generated_by_display=generated_by_display,
            requested_after_input_seq=request.requested_after_input_seq,
            requirements=tuple(requirements),
            conflicts=tuple(conflict_views),
            follow_ups=tuple(follow_up_views),
            unprocessed_inputs=tuple(unprocessed),
            question_plan=tuple(
                QuestionPlanView(
                    dimension_code=DimensionCode(node.dimension_code),
                    status=node.status,
                    next_question=(node.answer_coverage_json or {}).get("text_zh"),
                )
                for node in nodes
            ),
            previous_snapshot_revision=previous_snapshot_revision,
            change_scope_note=(
                "仅包含自上次同类型报告以来发生变化的项目"
                if report_type is ReportType.CHANGE and previous_created_at is not None
                else None
            ),
        )

    def _risk_flags(self, tenant_id: uuid.UUID, evidences: list[Evidence]) -> tuple[str, ...]:
        flags: set[str] = set()
        message_ids = {
            evidence.source_message_id for evidence in evidences if evidence.source_message_id is not None
        }
        for message_id in message_ids:
            analysis = self.analyses.latest_for_message(tenant_id, message_id)
            if analysis is None:
                continue
            for flag in (analysis.proposal_json or {}).get("risk_flags", []):
                flags.add(str(flag))
        return tuple(sorted(flags))

    def _changed_fields(
        self,
        tenant_id: uuid.UUID,
        requirement_id: uuid.UUID,
        previous_no: int,
        current_no: int,
    ) -> tuple[ReportFieldChangeView, ...]:
        before = {
            row.field_code: row
            for row in self.requirements.field_values(tenant_id, requirement_id, previous_no)
        }
        after = {
            row.field_code: row
            for row in self.requirements.field_values(tenant_id, requirement_id, current_no)
        }
        changes: list[ReportFieldChangeView] = []
        for field_code in sorted(set(before) | set(after)):
            old = before.get(field_code)
            new = after.get(field_code)
            old_signature = (
                (
                    old.normalized_value_json,
                    old.unit_code,
                    old.scope_json,
                    old.constraint_type,
                    old.field_status,
                )
                if old is not None
                else None
            )
            new_signature = (
                (
                    new.normalized_value_json,
                    new.unit_code,
                    new.scope_json,
                    new.constraint_type,
                    new.field_status,
                )
                if new is not None
                else None
            )
            if old_signature == new_signature:
                continue
            changes.append(
                ReportFieldChangeView(
                    field_code=field_code,
                    before=old.normalized_value_json if old is not None else None,
                    after=new.normalized_value_json if new is not None else None,
                )
            )
        return tuple(changes)

    # -- read ----------------------------------------------------------------
    def get(self, principal: Principal, report_id: uuid.UUID) -> ReportDetail:
        return self._detail(self._load(principal, report_id))

    def emergency_get(self, tenant_id: uuid.UUID, report_id: uuid.UUID) -> ReportDetail:
        """Read-only detail for an approved emergency access (T159)."""
        snapshot = self.reports.snapshot(tenant_id, report_id)
        if snapshot is None:
            raise ResourceNotFound("Report not found")
        return self._detail(snapshot)

    @staticmethod
    def _detail(snapshot) -> ReportDetail:
        unresolved = snapshot.snapshot_json.get("unresolved", {})
        summary = report_summary(
            snapshot,
            unresolved_total=int(unresolved.get("unresolved_total", 0)),
            collection_complete=bool(unresolved.get("is_complete", False)),
        )
        return ReportDetail(**summary.model_dump(), snapshot=snapshot.snapshot_json)

    def markdown(
        self,
        principal: Principal,
        report_id: uuid.UUID,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> ReportMarkdownResponse:
        snapshot = self._load(principal, report_id)
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="report.exported",
            resource_type="REPORT",
            resource_id=snapshot.id,
            request_id=request_id,
            source_ip=source_ip,
            after={
                "report_type": snapshot.report_type,
                "report_version": snapshot.report_version,
                "content_hash": snapshot.content_hash,
            },
        )
        return ReportMarkdownResponse(
            report_id=str(snapshot.id),
            report_version=snapshot.report_version,
            content_md=snapshot.content_md,
            content_hash=snapshot.content_hash,
        )

    def list_versions(self, principal: Principal, session_id: uuid.UUID) -> list[ReportSummary]:
        session = self.sessions.get(principal.tenant_id, session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        result = []
        for snapshot in self.reports.snapshots_for_session(principal.tenant_id, session_id):
            unresolved = snapshot.snapshot_json.get("unresolved", {})
            result.append(
                report_summary(
                    snapshot,
                    unresolved_total=int(unresolved.get("unresolved_total", 0)),
                    collection_complete=bool(unresolved.get("is_complete", False)),
                )
            )
        return result

    def _load(self, principal: Principal, report_id: uuid.UUID) -> ReportSnapshot:
        snapshot = self.reports.snapshot(principal.tenant_id, report_id)
        if snapshot is None:
            raise ResourceNotFound("Report not found")
        session = self.sessions.get(principal.tenant_id, snapshot.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        return snapshot
