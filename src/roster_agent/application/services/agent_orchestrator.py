"""Per-message agent pipeline (US1/US3/US4/US5).

Invariants:
  * a message may only be processed when it is the session's
    ``next_process_input_seq``;
  * failures never leave half-written requirements -- the whole unit of work is
    one transaction and the failure record is written separately;
  * the fencing token is re-checked before commit;
  * LISTENING still analyses but never asks a follow-up.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from roster_agent.application.dto.analysis_proposal import RequirementAction
from roster_agent.application.dto.api_models import (
    ConfirmRequirementRequest,
    ResolveConflictRequest,
    SessionControlRequest,
    StatusCommandRequest,
    WithdrawRequirementRequest,
)
from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    AssistantReplyRequest,
    ReplyField,
    ReplyLedgerItem,
)
from roster_agent.application.services.analysis_pipeline import (
    CommandKind,
    run_pipeline,
)
from roster_agent.application.services.assistant_reply_service import AssistantReplyService
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.conflict_service import ConflictService
from roster_agent.application.services.context_builder import ContextBuilder
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.field_display import format_field_value
from roster_agent.application.services.follow_up_service import FollowUpService
from roster_agent.application.services.intent_field_analyzer import IntentFieldAnalyzer
from roster_agent.application.services.question_plan_service import QuestionPlanService
from roster_agent.application.services.report_service import ReportService
from roster_agent.application.services.requirement_service import (
    CaptureResult,
    Discrepancy,
    RequirementService,
)
from roster_agent.application.services.response_composer import ResponseComposer
from roster_agent.application.services.session_lease import LeaseHandle, SessionLeaseService
from roster_agent.application.services.session_service import SessionService
from roster_agent.domain.catalog import CRITICAL_FIELD_CODES, get_catalog
from roster_agent.domain.enums import (
    DIMENSION_LABELS_ZH,
    AnalysisStatus,
    ConfirmationDecision,
    ConfirmationMethod,
    ConflictResolutionDecision,
    FollowUpStatus,
    Intent,
    MessageProcessingStatus,
    QuestionNodeStatus,
    QuestionPlanAction,
    ReportType,
    RequirementActionKind,
    RequirementStatus,
    SenderType,
    SessionControlCommand,
    SessionStatus,
)
from roster_agent.domain.errors import DomainError, InvalidStateTransition, SequenceBlocked
from roster_agent.domain.requirement.transitions import ACTIVE_STATUSES, can_transition
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.service import AuthenticatedIdentity, AuthService
from roster_agent.infrastructure.db.models.analysis import ExtractedField, MessageAnalysis
from roster_agent.infrastructure.db.models.job import LlmCall, ProcessingJob
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.models.requirement import Requirement
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.job_repository import JobRepository
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository
from roster_agent.infrastructure.observability.logging import get_logger
from roster_agent.infrastructure.observability.metrics import record_reply

logger = get_logger(__name__)

#: Intents that count as a substantive answer to the current open question.
_SUBSTANTIVE_ANSWER_INTENTS: frozenset[str] = frozenset(
    {Intent.ADD_REQUIREMENT.value, Intent.MODIFY_REQUIREMENT.value}
)
#: Any of these in the same turn means the user is not simply answering.
_NON_ANSWER_INTENTS: frozenset[str] = frozenset(
    {
        Intent.SKIP.value,
        Intent.DEFER.value,
        Intent.LISTEN.value,
        Intent.OFF_TOPIC.value,
        Intent.OUT_OF_SCOPE.value,
        Intent.SENSITIVE_PRIVACY.value,
        Intent.ASK_QUESTION.value,
        Intent.REPORT.value,
        Intent.CLOSE_SESSION.value,
    }
)


class ProcessStatus(StrEnum):
    COMPLETED = "COMPLETED"
    RETRY_WAIT = "RETRY_WAIT"
    FAILED_FINAL = "FAILED_FINAL"
    SKIPPED = "SKIPPED_PROCESSING"


@dataclass(slots=True)
class ProcessOutcome:
    status: ProcessStatus
    analysis_id: uuid.UUID | None = None
    requirement_ids: list[uuid.UUID] = field(default_factory=list)
    error_code: str | None = None


class AgentOrchestrator:
    def __init__(
        self,
        *,
        sessions: SessionRepository,
        messages: MessageRepository,
        analyses: AnalysisRepository,
        jobs: JobRepository,
        requirements: RequirementService,
        conflicts: ConflictService,
        follow_ups: FollowUpService,
        question_plans: QuestionPlanService,
        context_builder: ContextBuilder,
        analyzer: IntentFieldAnalyzer,
        composer: ResponseComposer,
        reply_service: AssistantReplyService,
        events: EventService,
        lease: SessionLeaseService,
        audit: AuditService,
        authz: AuthorizationService,
        report_service: ReportService | None = None,
        session_service: SessionService | None = None,
        auth: AuthService | None = None,
        max_attempts: int = 3,
    ) -> None:
        self.sessions = sessions
        self.messages = messages
        self.analyses = analyses
        self.jobs = jobs
        self.requirements = requirements
        self.conflicts = conflicts
        self.follow_ups = follow_ups
        self.question_plans = question_plans
        self.context_builder = context_builder
        self.analyzer = analyzer
        self.composer = composer
        self.reply_service = reply_service
        self.events = events
        self.lease = lease
        self.audit = audit
        self.authz = authz
        self.report_service = report_service
        self.session_service = session_service
        self.auth = auth
        self.max_attempts = max_attempts

    # =====================================================================
    # Happy path
    # =====================================================================
    def process_message(
        self,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        handle: LeaseHandle,
    ) -> ProcessOutcome:
        session = self.sessions.lock_or_raise(tenant_id, session_id)
        message = self.messages.get(tenant_id, message_id)
        if message is None or message.session_id != session_id:
            raise DomainError("Message does not belong to the session")
        if message.processing_status in {
            MessageProcessingStatus.COMPLETED.value,
            MessageProcessingStatus.SKIPPED_PROCESSING.value,
        }:
            return ProcessOutcome(status=ProcessStatus.COMPLETED)
        if message.input_seq != session.next_process_input_seq:
            raise SequenceBlocked(
                "Earlier user input is still unprocessed",
                details={
                    "expected_input_seq": session.next_process_input_seq,
                    "actual_input_seq": message.input_seq,
                },
            )
        now = datetime.now(UTC)
        job = self.jobs.by_message_and_type(tenant_id, message.id, "DRAIN_SESSION")
        if job is None:
            job = ProcessingJob(
                tenant_id=tenant_id,
                session_id=session.id,
                message_id=message.id,
                job_type="DRAIN_SESSION",
                status="RUNNING",
                max_attempts=self.max_attempts,
            )
            self.jobs.add_job(job)
        job.status = "RUNNING"
        job.attempts = job.attempts + 1
        job.started_at = job.started_at or now
        message.processing_status = MessageProcessingStatus.PROCESSING.value
        message.error_code = None
        session.processing_blocked_message_id = None
        session.processing_block_reason = None
        self.sessions.touch(session)

        selection_before = self.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        context = self.context_builder.build(
            tenant_id=tenant_id,
            session_id=session.id,
            next_question=selection_before.main.text_zh if selection_before else None,
        )
        analyzer_result = self.analyzer.analyze(
            content=message.content_redacted, context_text=context.render()
        )
        pipeline = run_pipeline(analyzer_result.payload, message_text=message.content_redacted)
        attempt_no = self.analyses.next_attempt_no(tenant_id, message.id)
        analysis = MessageAnalysis(
            tenant_id=tenant_id,
            message_id=message.id,
            attempt_no=attempt_no,
            analysis_status=AnalysisStatus.SUCCEEDED.value,
            schema_version=analyzer_result.prompt.schema_version,
            primary_intent=pipeline.proposal.primary_intent.value,
            secondary_intents_json=[i.value for i in pipeline.proposal.secondary_intents],
            proposal_json=analyzer_result.payload,
            model_provider=analyzer_result.provider,
            model_name=analyzer_result.model,
            prompt_version=analyzer_result.prompt.version,
            prompt_hash=analyzer_result.prompt.content_hash,
            base_session_revision=session.revision,
        )
        self.analyses.add(analysis)
        self._record_llm_call(
            tenant_id=tenant_id,
            message_id=message.id,
            analysis_id=analysis.id,
            provider=analyzer_result.provider,
            model=analyzer_result.model,
            prompt_version=analyzer_result.prompt.version,
            prompt_hash=analyzer_result.prompt.content_hash,
            schema_version=analyzer_result.prompt.schema_version,
            input_tokens=analyzer_result.input_tokens,
            output_tokens=analyzer_result.output_tokens,
            latency_ms=analyzer_result.latency_ms,
            status="SUCCESS",
        )
        field_rows = self._persist_fields(tenant_id=tenant_id, analysis=analysis, pipeline=pipeline)

        priority_question, performed_actions_list = self._handle_pending_action(
            session=session,
            message=message,
            proposal=pipeline.proposal,
            analysis=analysis,
            pipeline=pipeline,
            field_rows=field_rows,
        )
        performed_actions = list(performed_actions_list)
        action_clarification, action_performed = self._apply_requirement_actions(
            session=session,
            message=message,
            proposal=pipeline.proposal,
        )
        performed_actions.extend(action_performed)
        if action_clarification is not None:
            priority_question = action_clarification
        question_kind = "PLANNED"
        discrepancy_block: tuple[str, str, str] | None = None
        pending = session.pending_action_json or {}
        if priority_question is not None and pending.get("kind") == "CONFLICT":
            question_kind = "CONFLICT"
        elif priority_question is not None and priority_question[0] is None:
            question_kind = "DISCREPANCY"
            if pending.get("kind") == "DISCREPANCY":
                discrepancy_block = (
                    str(pending.get("field_label") or pending.get("field_code") or ""),
                    str(pending.get("old_value")),
                    str(pending.get("new_value")),
                )
        capture_results: dict[uuid.UUID, CaptureResult] = {}
        changed: set[uuid.UUID] = set()
        commands = () if action_clarification is not None else pipeline.commands
        for command in commands:
            if command.kind is CommandKind.CAPTURE_FIELDS and command.dimension is not None:
                rows = [
                    field_rows[(command.dimension.value, item.field_code, item.source_start_utf16)]
                    for item in command.fields
                    if (command.dimension.value, item.field_code, item.source_start_utf16) in field_rows
                ]
                if not rows:
                    continue
                target = None
                if command.intent is Intent.MODIFY_REQUIREMENT:
                    # Quickstart V2 / technical solution 13.2: a modification
                    # appends a version to the (unique) target requirement when
                    # one can be resolved; otherwise it becomes a new candidate.
                    target = self.requirements.resolve_capture_target(
                        session,
                        dimension=command.dimension,
                        display_nos=command.target_display_nos,
                        fields=rows,
                    )
                capture = self.requirements.capture_dimension_with_discrepancies(
                    session=session,
                    message=message,
                    analysis=analysis,
                    fields=rows,
                    target=target,
                )
                requirement = capture.requirement
                capture_results[requirement.id] = capture
                changed.add(requirement.id)
                self.question_plans.update_coverage(
                    session,
                    dimension_code=command.dimension,
                    covered_fields={item.field_code for item in command.fields},
                    critical_fields=CRITICAL_FIELD_CODES,
                )
            elif command.kind is CommandKind.DEFER_DIMENSION:
                if command.dimension is None:
                    priority_question = (
                        "Q-DEFER-CLARIFY",
                        "您想先延后哪一部分？",
                    )
                else:
                    node_ids = [
                        node.question_id
                        for node in self.question_plans.nodes.for_dimension(
                            tenant_id, session.id, command.dimension.value
                        )
                    ]
                    if node_ids:
                        self._apply_plan_action(
                            session,
                            message,
                            action=QuestionPlanAction.DEFER,
                            question_ids=node_ids,
                            reason="用户表示稍后再谈",
                        )
            elif command.kind is CommandKind.SKIP_CURRENT:
                if selection_before is None:
                    priority_question = (
                        "Q-SKIP-CLARIFY",
                        "当前没有可跳过的问题，您想先补充哪部分？",
                    )
                else:
                    self._apply_plan_action(
                        session,
                        message,
                        action=QuestionPlanAction.SKIP,
                        question_ids=[selection_before.main.question_id],
                        reason="用户表示跳过",
                    )
            elif command.kind is CommandKind.LISTEN:
                self._control_session(session, message, SessionControlCommand.LISTEN)
            elif command.kind is CommandKind.RESUME:
                if SessionStatus(session.status) is SessionStatus.LISTENING:
                    self._control_session(session, message, SessionControlCommand.RESUME)
            elif command.kind is CommandKind.REQUEST_REPORT:
                if SessionStatus(session.status) is SessionStatus.LISTENING:
                    self._control_session(session, message, SessionControlCommand.RESUME)
                if not self._request_report(session, message):
                    priority_question = (
                        "Q-REPORT-FAILED",
                        "报告请求暂时没有创建成功，您可以稍后再试。要继续补充其他排班信息吗？",
                    )
            elif command.kind is CommandKind.CLOSE_SESSION:
                self._control_session(session, message, SessionControlCommand.CLOSE)
            elif command.kind in {
                CommandKind.REQUEST_CONFIRMATION,
                CommandKind.REQUEST_WITHDRAWAL,
            }:
                # Handled before the command loop via the pending-action flow.
                continue

        if changed:
            self.conflicts.detect_for_session(session, changed_requirement_ids=changed)
            for requirement_id, capture in capture_results.items():
                requirement = self.requirements.load_for_worker(tenant_id, requirement_id)
                if requirement is None:
                    continue
                if RequirementStatus(requirement.status) is RequirementStatus.CONFLICT:
                    continue
                if capture.discrepancies:
                    # A value change in the same turn supersedes a pending
                    # confirmation created before capture. Ask the discrepancy
                    # against the newly appended version.
                    discrepancy = capture.discrepancies[0]
                    discrepancy_block = self._set_discrepancy_pending(
                        session, message, requirement, discrepancy
                    )
                    priority_question = (
                        None,
                        self._discrepancy_question_text(session.pending_action_json or {}),
                    )
                    question_kind = "DISCREPANCY"
                    continue
                self._refresh_pending_version(session, requirement)
                if self.requirements.auto_confirm_user_statement(
                    session=session,
                    message=message,
                    requirement=requirement,
                ):
                    performed_actions.append("AUTO_CONFIRM")
            external_confirmation = "EXTERNAL_CONFIRMATION_REQUIRED" in pipeline.proposal.risk_flags
            for requirement_id in changed:
                requirement = self.requirements.load_for_worker(tenant_id, requirement_id)
                if requirement is not None:
                    self.follow_ups.ensure_authority_follow_up(session, requirement)
                    if external_confirmation:
                        self.follow_ups.ensure_external_confirmation(session, requirement, role=None)

        self._mark_answered_if_needed(
            session=session,
            selection=selection_before,
            intents=frozenset(intent.value for intent in pipeline.proposal.all_intents()),
            priority_question=priority_question,
        )
        self.events.emit(
            session,
            "analysis.completed",
            {
                "message_id": str(message.id),
                "analysis_id": str(analysis.id),
                "analysis_status": analysis.analysis_status,
                "primary_intent": analysis.primary_intent,
            },
        )
        self._compose_and_send(
            session=session,
            message=message,
            analysis=analysis,
            pipeline=pipeline,
            changed_count=len(changed),
            priority_question=priority_question,
            question_kind=question_kind,
            discrepancy_block=discrepancy_block,
            performed_actions=tuple(performed_actions),
        )
        self._complete_message(session, message, job, now)
        self.lease.ensure_still_held(handle)
        return ProcessOutcome(
            status=ProcessStatus.COMPLETED,
            analysis_id=analysis.id,
            requirement_ids=sorted(changed, key=str),
        )

    def _persist_fields(
        self, *, tenant_id: uuid.UUID, analysis: MessageAnalysis, pipeline: Any
    ) -> dict[tuple[str, str, int], ExtractedField]:
        rows: dict[tuple[str, str, int], ExtractedField] = {}
        for item in pipeline.fields:
            row = ExtractedField(
                tenant_id=tenant_id,
                analysis_id=analysis.id,
                dimension_code=item.dimension,
                field_code=item.field_code,
                raw_text=item.raw_text,
                raw_value_json=item.raw_value,
                normalized_value_json=item.normalized_value,
                value_type=item.value_type.value,
                unit_code=item.unit_code,
                scope_json=item.scope,
                constraint_type=item.constraint_type,
                confidence_level=item.confidence_level.value,
                field_status=item.field_status.value,
                source_start_utf16=item.source_start_utf16,
                source_end_utf16=item.source_end_utf16,
            )
            self.analyses.session.add(row)
            self.analyses.session.flush()
            rows[(item.dimension, item.field_code, item.source_start_utf16)] = row
        return rows

    def _record_llm_call(
        self,
        *,
        tenant_id: uuid.UUID,
        message_id: uuid.UUID,
        analysis_id: uuid.UUID | None,
        provider: str,
        model: str,
        prompt_version: str,
        prompt_hash: str,
        schema_version: str,
        input_tokens: int | None,
        output_tokens: int | None,
        latency_ms: int | None,
        status: str,
        error_code: str | None = None,
    ) -> None:
        self.analyses.add_llm_call(
            LlmCall(
                tenant_id=tenant_id,
                message_id=message_id,
                analysis_id=analysis_id,
                provider=provider,
                model=model,
                prompt_version=prompt_version,
                prompt_hash=prompt_hash,
                schema_version=schema_version,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                status=status,
                error_code=error_code,
            )
        )

    # =====================================================================
    # Chat controls / pending confirmation
    # =====================================================================
    _PENDING_BUSINESS_INTENTS = frozenset(
        {Intent.ADD_REQUIREMENT, Intent.MODIFY_REQUIREMENT, Intent.WITHDRAW_REQUIREMENT}
    )

    def _handle_pending_action(
        self,
        *,
        session: Session,
        message: Message,
        proposal: Any,
        analysis: MessageAnalysis,
        pipeline: Any,
        field_rows: dict[tuple[str, str, int], ExtractedField],
    ) -> tuple[tuple[str | None, str] | None, tuple[str, ...]]:
        intents = set(proposal.all_intents())
        pending = session.pending_action_json
        if pending:
            kind = str(pending.get("kind"))
            if kind == "CONFLICT":
                if Intent.RESOLVE_CONFLICT in intents and proposal.conflict_resolution is not None:
                    actions = self._execute_conflict_resolution(
                        session,
                        message,
                        pending,
                        proposal,
                        analysis=analysis,
                        pipeline=pipeline,
                        field_rows=field_rows,
                    )
                    session.pending_action_json = None
                    self.sessions.touch(session)
                    return None, actions
                if Intent.RESOLVE_CONFLICT in intents:
                    return self._pending_conflict_question(pending), ()
                if intents & self._PENDING_BUSINESS_INTENTS:
                    session.pending_action_json = None
                    self.sessions.touch(session)
                else:
                    return None, ()
            elif kind == "DISCREPANCY":
                if Intent.CONFIRM_REQUIREMENT in intents:
                    decision = proposal.confirmation_decision
                    if decision is ConfirmationDecision.CONFIRM:
                        try:
                            self._execute_discrepancy_confirm(session, message, pending)
                        except DomainError as exc:
                            logger.warning(
                                "pending_discrepancy.confirm_failed",
                                session_id=str(session.id),
                                message_id=str(message.id),
                                error_code=exc.code,
                            )
                            session.pending_action_json = None
                            self.sessions.touch(session)
                            return self._pending_failure_question("CONFIRM"), ()
                        session.pending_action_json = None
                        self.sessions.touch(session)
                        return None, ("CONFIRM",)
                    if decision is ConfirmationDecision.REJECT:
                        try:
                            self._execute_discrepancy_reject(session, message, pending)
                        except DomainError as exc:
                            logger.warning(
                                "pending_discrepancy.reject_failed",
                                session_id=str(session.id),
                                message_id=str(message.id),
                                error_code=exc.code,
                            )
                            session.pending_action_json = None
                            self.sessions.touch(session)
                            return self._pending_failure_question("REJECT"), ()
                        session.pending_action_json = None
                        self.sessions.touch(session)
                        return None, ("REJECT",)
                    return (None, self._discrepancy_question_text(pending)), ()
                if not (intents & self._PENDING_BUSINESS_INTENTS):
                    # Control-only or off-topic turns must not silently drop a
                    # pending confirmation/discrepancy.
                    return None, ()
                session.pending_action_json = None
                self.sessions.touch(session)

            elif Intent.CONFIRM_REQUIREMENT in intents:
                decision = proposal.confirmation_decision
                if decision is ConfirmationDecision.CONFIRM:
                    try:
                        self._execute_pending_action(session, message, pending)
                    except DomainError as exc:
                        logger.warning(
                            "pending_action.failed",
                            session_id=str(session.id),
                            message_id=str(message.id),
                            error_code=exc.code,
                        )
                        session.pending_action_json = None
                        self.sessions.touch(session)
                        return self._pending_failure_question(kind), ()
                    session.pending_action_json = None
                    self.sessions.touch(session)
                    return None, (kind,)
                if decision is ConfirmationDecision.REJECT:
                    session.pending_action_json = None
                    self.sessions.touch(session)
                    return None, ("REJECT",)
                return ("Q-CONFIRM-CLARIFY", "请明确回复：确认还是取消？"), ()
            elif intents & self._PENDING_BUSINESS_INTENTS:
                # A new business message supersedes the pending question; a
                # WITHDRAW intent is handled again below after clearing.
                session.pending_action_json = None
                self.sessions.touch(session)
            else:
                return None, ()

        if Intent.WITHDRAW_REQUIREMENT in intents:
            return self._request_pending_action(session, message, proposal, "WITHDRAW"), ()
        if Intent.CONFIRM_REQUIREMENT in intents:
            return self._request_pending_action(session, message, proposal, "CONFIRM"), ()
        return None, ()

    @staticmethod
    def _pending_conflict_question(pending: dict) -> tuple[None, str]:
        return (
            None,
            str(pending.get("question") or "请明确选择保留哪一条需求，或给出替代方案。"),
        )

    def _set_conflict_pending(self, session: Session, message: Message, conflict: Any, links: Any) -> None:
        participants: list[dict[str, Any]] = []
        for link in links:
            requirement = self.requirements.requirements.get(session.tenant_id, link.requirement_id)
            if requirement is None:
                continue
            participants.append(
                {
                    "requirement_id": str(requirement.id),
                    "display_no": requirement.display_no,
                    "version_no": requirement.current_version,
                }
            )
        if not participants:
            return
        session.pending_action_json = {
            "kind": "CONFLICT",
            "conflict_id": str(conflict.id),
            "question": conflict.resolution_question,
            "participants": participants,
            "created_at": datetime.now(UTC).isoformat(),
            "source_message_id": str(message.id),
        }
        self.sessions.touch(session)

    def _execute_conflict_resolution(
        self,
        session: Session,
        message: Message,
        pending: dict,
        proposal: Any,
        *,
        analysis: MessageAnalysis,
        pipeline: Any,
        field_rows: dict[tuple[str, str, int], ExtractedField],
    ) -> tuple[str, ...]:
        principal = self._principal_for(session, message)
        if principal is None:
            raise DomainError("Cannot resolve conflict without a principal")
        resolution = proposal.conflict_resolution
        if resolution is None:
            raise DomainError("Conflict resolution is missing")
        participants = list(pending.get("participants") or [])
        if not participants:
            raise DomainError("Pending conflict has no participants")
        chosen = None
        if resolution.decision is ConflictResolutionDecision.KEEP_PARTICIPANT:
            chosen = next(
                (item for item in participants if item["display_no"] == resolution.chosen_display_no),
                None,
            )
        else:
            chosen = next(
                (item for item in participants if item["display_no"] == resolution.chosen_display_no),
                participants[0],
            )
        if chosen is None:
            raise DomainError("Chosen conflict participant is not pending")
        expected_versions = {str(item["requirement_id"]): int(item["version_no"]) for item in participants}
        summary = resolution.summary or f"按 {chosen['display_no']} 处理"
        self.conflicts.resolve(
            principal,
            uuid.UUID(str(pending["conflict_id"])),
            ResolveConflictRequest(
                resolution_summary=summary,
                resulting_requirement_ids=[str(chosen["requirement_id"])],
                expected_versions=expected_versions,
            ),
        )
        actions: list[str] = ["CONFLICT"]
        if resolution.decision is ConflictResolutionDecision.KEEP_PARTICIPANT:
            for item in participants:
                if item["requirement_id"] == chosen["requirement_id"]:
                    continue
                self.requirements.withdraw(
                    principal,
                    uuid.UUID(str(item["requirement_id"])),
                    WithdrawRequirementRequest(
                        expected_version=int(item["version_no"]),
                        reason="冲突解决未选中",
                    ),
                )
                actions.append("WITHDRAW")

        chosen_requirement = self.requirements.load_for_worker(
            session.tenant_id, uuid.UUID(str(chosen["requirement_id"]))
        )
        if chosen_requirement is not None and pipeline.fields:
            grouped: dict[str, list[Any]] = {}
            for item in pipeline.fields:
                grouped.setdefault(item.dimension, []).append(item)
            rows = [
                field_rows[(item.dimension, item.field_code, item.source_start_utf16)]
                for item in grouped.get(chosen_requirement.dimension_code, [])
                if (item.dimension, item.field_code, item.source_start_utf16) in field_rows
            ]
            if rows:
                self.requirements.capture_dimension_with_discrepancies(
                    session=session,
                    message=message,
                    analysis=analysis,
                    fields=rows,
                    target=chosen_requirement,
                )
                chosen_requirement = self.requirements.load_for_worker(
                    session.tenant_id, uuid.UUID(str(chosen["requirement_id"]))
                )
        if chosen_requirement is not None and self.requirements.auto_confirm_user_statement(
            session=session,
            message=message,
            requirement=chosen_requirement,
        ):
            actions.append("AUTO_CONFIRM")
        return tuple(actions)

    def _apply_requirement_actions(
        self,
        *,
        session: Session,
        message: Message,
        proposal: Any,
    ) -> tuple[tuple[str | None, str] | None, tuple[str, ...]]:
        actions: tuple[RequirementAction, ...] = tuple(proposal.requirement_actions or ())
        if not actions:
            return None, ()
        principal = self._principal_for(session, message)
        if principal is None:
            return ("Q-REQUIREMENT-ACTION", "暂时无法处理这条需求动作，请稍后再试。"), ()
        by_display = {
            row.display_no: row
            for row in self.requirements.requirements.list_for_session(session.tenant_id, session.id)
        }
        status_targets = {
            RequirementActionKind.DEFER: RequirementStatus.DEFERRED,
            RequirementActionKind.SKIP: RequirementStatus.SKIPPED,
            RequirementActionKind.NOT_APPLICABLE: RequirementStatus.NOT_APPLICABLE,
            RequirementActionKind.FOLLOW_UP: RequirementStatus.FOLLOW_UP,
        }
        resolved: list[tuple[RequirementAction, Requirement, Any]] = []
        for action in actions:
            requirement = by_display.get(action.display_no)
            if requirement is None or RequirementStatus(requirement.status) not in ACTIVE_STATUSES:
                return (
                    "Q-REQUIREMENT-ACTION",
                    f"没有找到可选中的 {action.display_no}，请确认要操作哪一条需求。",
                ), ()
            target_status = status_targets.get(action.action)
            if (
                target_status is not None
                and target_status is not RequirementStatus.FOLLOW_UP
                and not can_transition(RequirementStatus(requirement.status), target_status)
            ):
                return (
                    "Q-REQUIREMENT-ACTION",
                    f"{requirement.display_no} 当前状态不能执行该动作。",
                ), ()
            if action.action in {
                RequirementActionKind.RESOLVE_FOLLOW_UP,
                RequirementActionKind.CANCEL_FOLLOW_UP,
            }:
                assert action.follow_up_type is not None
                rows = self.follow_ups.open_for_type(session.tenant_id, requirement.id, action.follow_up_type)
                if not rows:
                    return (
                        "Q-REQUIREMENT-ACTION",
                        f"{requirement.display_no} 没有该类型的待处理事项。",
                    ), ()
            resolved.append((action, requirement, target_status))

        performed: list[str] = []
        for action, requirement, target_status in resolved:
            if action.action in {
                RequirementActionKind.DEFER,
                RequirementActionKind.SKIP,
                RequirementActionKind.NOT_APPLICABLE,
            }:
                assert target_status is not None
                self.requirements.status_command(
                    principal,
                    requirement.id,
                    StatusCommandRequest(
                        expected_version=requirement.current_version,
                        target_status=target_status,
                        reason=action.reason,
                    ),
                )
                performed.append(action.action.value)
            elif action.action is RequirementActionKind.FOLLOW_UP:
                assert action.follow_up_type is not None
                self.follow_ups.ensure_for_type(
                    session,
                    requirement,
                    follow_up_type=action.follow_up_type,
                    todo=f"{requirement.display_no} 需要跟进：{action.reason}",
                )
                if can_transition(RequirementStatus(requirement.status), RequirementStatus.FOLLOW_UP):
                    self.requirements.status_command(
                        principal,
                        requirement.id,
                        StatusCommandRequest(
                            expected_version=requirement.current_version,
                            target_status=RequirementStatus.FOLLOW_UP,
                            reason=action.reason,
                        ),
                    )
                performed.append(action.action.value)
            else:
                assert action.follow_up_type is not None
                target = (
                    FollowUpStatus.RESOLVED
                    if action.action is RequirementActionKind.RESOLVE_FOLLOW_UP
                    else FollowUpStatus.CANCELLED
                )
                self.follow_ups.update_status_for_type(
                    principal,
                    requirement.id,
                    follow_up_type=action.follow_up_type,
                    target_status=target,
                )
                self.audit.record(
                    tenant_id=session.tenant_id,
                    actor_user_id=message.actor_user_id,
                    action="follow_up.updated",
                    resource_type="REQUIREMENT",
                    resource_id=requirement.id,
                    after={
                        "follow_up_type": action.follow_up_type.value,
                        "status": target.value,
                    },
                )
                self.events.emit(
                    session,
                    "requirement.updated",
                    {
                        "requirement_id": str(requirement.id),
                        "display_no": requirement.display_no,
                        "version_no": requirement.current_version,
                        "changed_fields": ["follow_up"],
                    },
                )
                performed.append(action.action.value)
        return None, tuple(performed)

    @staticmethod
    def _pending_failure_question(kind: str) -> tuple[str, str]:
        action = "撤回" if kind == "WITHDRAW" else "确认"
        return (
            "Q-PENDING-FAILED",
            f"{action}没有成功，可能版本已变化；请刷新后重试，或继续补充其他信息。",
        )

    def _refresh_pending_version(self, session: Session, requirement: Requirement) -> None:
        pending = session.pending_action_json
        if not pending or pending.get("kind") not in {"CONFIRM", "WITHDRAW"}:
            return
        if str(pending.get("requirement_id")) != str(requirement.id):
            return
        pending = dict(pending)
        pending["version_no"] = requirement.current_version
        pending["display_no"] = requirement.display_no
        session.pending_action_json = pending
        self.sessions.touch(session)

    def _set_discrepancy_pending(
        self,
        session: Session,
        message: Message,
        requirement: Requirement,
        discrepancy: Discrepancy,
    ) -> tuple[str, str, str]:
        catalog = get_catalog()
        definition = catalog.get(discrepancy.field_code) if discrepancy.field_code in catalog else None
        label = definition.label_zh if definition else discrepancy.field_code
        session.pending_action_json = {
            "kind": "DISCREPANCY",
            "requirement_id": str(requirement.id),
            "display_no": requirement.display_no,
            "version_no": requirement.current_version,
            "previous_version_no": max(1, requirement.current_version - 1),
            "status_before": discrepancy.status_before.value,
            "field_code": discrepancy.field_code,
            "field_label": label,
            "old_value": discrepancy.old_value,
            "new_value": discrepancy.new_value,
            "source_message_id": str(message.id),
            "created_at": datetime.now(UTC).isoformat(),
        }
        self.sessions.touch(session)
        return label, str(discrepancy.old_value), str(discrepancy.new_value)

    @staticmethod
    def _discrepancy_question_text(pending: dict) -> str:
        field_code = str(pending.get("field_code") or "")
        definition = get_catalog().get(field_code) if field_code in get_catalog() else None
        label = definition.label_zh if definition else field_code
        old_value = pending.get("old_value")
        new_value = pending.get("new_value")
        return f"之前{label}是 {old_value}，现在改成 {new_value}，按最新 {new_value} 更新吗？"

    def _execute_discrepancy_confirm(self, session: Session, message: Message, pending: dict) -> None:
        principal = self._principal_for(session, message)
        if principal is None:
            return
        self.requirements.confirm(
            principal,
            uuid.UUID(str(pending["requirement_id"])),
            ConfirmRequirementRequest(
                expected_version=int(pending["version_no"]),
                confirmation_method=ConfirmationMethod.EXPLICIT_TEXT,
                confirmation_note="用户确认按最新值更新",
            ),
        )

    def _execute_discrepancy_reject(self, session: Session, message: Message, pending: dict) -> None:
        principal = self._principal_for(session, message)
        if principal is None:
            return
        self.requirements.revert_rejected_update(
            principal,
            uuid.UUID(str(pending["requirement_id"])),
            expected_version=int(pending["version_no"]),
            previous_version_no=int(pending["previous_version_no"]),
            status_before=RequirementStatus(str(pending["status_before"])),
            source_message_id=message.id,
        )

    def _request_pending_action(
        self,
        session: Session,
        message: Message,
        proposal: Any,
        kind: str,
    ) -> tuple[str, str]:
        target = self._resolve_confirmation_target(session, proposal, message, kind)
        prefix = "Q-WITHDRAW" if kind == "WITHDRAW" else "Q-CONFIRM"
        if target is None:
            return (
                f"{prefix}-CLARIFY",
                "请告诉我具体是哪条需求（例如 REQ-003）。",
            )
        status = RequirementStatus(target.status)
        if kind == "CONFIRM" and status is not RequirementStatus.TO_CONFIRM:
            return (
                f"{prefix}-{target.display_no}",
                f"{target.display_no} 当前状态是 {status.value}，暂不能确认。您想先补充哪部分信息？",
            )
        if kind == "WITHDRAW" and not can_transition(status, RequirementStatus.WITHDRAWN):
            return (
                f"{prefix}-{target.display_no}",
                f"{target.display_no} 当前状态不能撤回。",
            )
        session.pending_action_json = {
            "kind": kind,
            "requirement_id": str(target.id),
            "display_no": target.display_no,
            "version_no": target.current_version,
            "created_at": datetime.now(UTC).isoformat(),
            "source_message_id": str(message.id),
        }
        self.sessions.touch(session)
        if kind == "WITHDRAW":
            return (
                f"{prefix}-{target.display_no}",
                f"确认撤回 {target.display_no} 的当前版本吗？",
            )
        return (
            f"{prefix}-{target.display_no}",
            f"确认 {target.display_no} 的当前版本吗？",
        )

    def _resolve_confirmation_target(
        self,
        session: Session,
        proposal: Any,
        message: Message,
        kind: str,
    ) -> Requirement | None:
        candidates: list[Requirement] = []
        for row in self.requirements.requirements.list_for_session(session.tenant_id, session.id):
            status = RequirementStatus(row.status)
            if status not in ACTIVE_STATUSES:
                continue
            if kind == "CONFIRM" and status is not RequirementStatus.TO_CONFIRM:
                continue
            if kind == "WITHDRAW" and not can_transition(status, RequirementStatus.WITHDRAWN):
                continue
            candidates.append(row)
        references = {ref.display_no for ref in proposal.requirement_references}
        references.update(re.findall(r"REQ-[0-9]{1,6}", message.content_redacted))
        if references:
            matched = [row for row in candidates if row.display_no in references]
            return matched[0] if len(matched) == 1 else None
        return candidates[0] if len(candidates) == 1 else None

    def _execute_pending_action(self, session: Session, message: Message, pending: dict) -> None:
        principal = self._principal_for(session, message)
        if principal is None:
            return
        requirement_id = uuid.UUID(str(pending["requirement_id"]))
        version_no = int(pending["version_no"])
        if str(pending.get("kind")) == "WITHDRAW":
            self.requirements.withdraw(
                principal,
                requirement_id,
                WithdrawRequirementRequest(
                    expected_version=version_no,
                    reason="用户在对话中确认撤回",
                ),
            )
            return
        self.requirements.confirm(
            principal,
            requirement_id,
            ConfirmRequirementRequest(
                expected_version=version_no,
                confirmation_method=ConfirmationMethod.EXPLICIT_TEXT,
                confirmation_note="用户在对话中确认",
            ),
        )

    def _principal_for(self, session: Session, message: Message) -> Any | None:
        if self.auth is None:
            return None
        actor_id = message.actor_user_id or session.created_by
        return self.auth.principal_for(AuthenticatedIdentity(user_id=actor_id, tenant_id=session.tenant_id))

    def _apply_plan_action(
        self,
        session: Session,
        message: Message,
        *,
        action: QuestionPlanAction,
        question_ids: list[str],
        reason: str,
    ) -> int:
        revision = self.question_plans.apply_action(
            session,
            action=action,
            question_ids=question_ids,
            expected_plan_revision=session.question_plan_revision,
            reason=reason,
        )
        payload = {
            "plan_revision": revision,
            "action": action.value,
            "question_ids": question_ids[:50],
        }
        self.events.emit(session, "question_plan.updated", payload)
        self.audit.record(
            tenant_id=session.tenant_id,
            actor_user_id=message.actor_user_id,
            action="question_plan.updated",
            resource_type="SESSION",
            resource_id=session.id,
            after={"action": action.value, "question_ids": question_ids[:50]},
        )
        return revision

    def _control_session(
        self,
        session: Session,
        message: Message,
        command: SessionControlCommand,
    ) -> bool:
        if self.session_service is None:
            return False
        principal = self._principal_for(session, message)
        if principal is None:
            return False
        try:
            self.session_service.control(
                principal,
                session.id,
                SessionControlRequest(
                    command=command,
                    expected_session_revision=session.revision,
                    reason="用户在对话中控制",
                ),
            )
            return True
        except (DomainError, InvalidStateTransition):
            return False

    def _request_report(self, session: Session, message: Message) -> bool:
        if self.report_service is None:
            return False
        principal = self._principal_for(session, message)
        if principal is None:
            return False
        try:
            self.report_service.request(
                principal,
                session.id,
                report_type=ReportType.STAGE,
                requested_after_input_seq=None,
                idempotency_key=f"report:{message.id}",
            )
            return True
        except DomainError:
            return False

    def _consecutive_redirect_count(self, session: Session) -> int:
        turns = self.messages.recent_turns(session.tenant_id, session.id, limit=8)
        count = 0
        for turn in reversed(turns):
            if turn.sender_type != "USER":
                continue
            analysis = self.analyses.latest_for_message(session.tenant_id, turn.id)
            if analysis is None or analysis.primary_intent not in {"OFF_TOPIC", "OUT_OF_SCOPE"}:
                break
            count += 1
        return count

    @staticmethod
    def _exact_field_value(field: Any) -> str:
        return str(
            field.normalized_value
            if field.normalized_value is not None
            else field.raw_value
            if field.raw_value is not None
            else field.raw_text
        )

    @staticmethod
    def _missing_reply_fields(selection: Any) -> tuple[ReplyField, ...]:
        if selection is None:
            return ()
        catalog = get_catalog()
        return tuple(
            ReplyField(field_code=code, label_zh=catalog.get(code).label_zh)
            for code in selection.missing_fields
        )

    def _mark_asked_if_needed(
        self,
        *,
        session: Session,
        selection: Any,
        conflict_question: Any,
        outcome: Any,
    ) -> None:
        """Only mark a planned question asked when the persisted reply asks it.

        Safety, product-help and no-reply outcomes must not advance the plan.
        """
        if (
            selection is not None
            and conflict_question is None
            and outcome.asked_question_id == selection.main.question_id
        ):
            self.question_plans.mark_asked(session, selection)

    def _mark_answered_if_needed(
        self,
        *,
        session: Session,
        selection: Any,
        intents: frozenset[str],
        priority_question: tuple[str | None, str] | None,
    ) -> None:
        """Advance an ASKED ANSWER node after a substantive user reply.

        FIELDS nodes advance through coverage/follow-up cap instead.  A turn
        that also contains a control, redirect or privacy intent keeps the
        question open; a discrepancy question takes precedence.
        """
        if priority_question is not None or selection is None:
            return
        main = selection.main
        if main.status is not QuestionNodeStatus.ASKED:
            return
        if main.completion_mode != "ANSWER":
            return
        if not (intents & _SUBSTANTIVE_ANSWER_INTENTS):
            return
        if intents & _NON_ANSWER_INTENTS:
            return
        self.question_plans.mark_answered(session, main.question_id)

    def _compose_and_send(
        self,
        *,
        session: Session,
        message: Message,
        analysis: MessageAnalysis,
        pipeline: Any,
        changed_count: int,
        priority_question: tuple[str | None, str] | None = None,
        question_kind: str = "PLANNED",
        discrepancy_block: tuple[str, str, str] | None = None,
        performed_actions: tuple[str, ...] = (),
    ) -> None:
        pending = session.pending_action_json or {}
        conflict_question: str | None = None
        if pending.get("kind") == "CONFLICT":
            conflict_question = str(pending.get("question") or "")
        elif priority_question is None:
            found = self.conflicts.open_high_conflict(session)
            if found is not None:
                conflict, links = found
                self._set_conflict_pending(session, message, conflict, links)
                conflict_question = conflict.resolution_question
        selection = self.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        intents = set(pipeline.proposal.all_intents())
        missing_reply_fields = (
            ()
            if priority_question is not None or conflict_question
            else self._missing_reply_fields(selection)
        )
        fallback = self.composer.compose(
            session_status=session.status,
            intents=intents,
            selection=selection,
            captured_count=changed_count,
            conflict_question=conflict_question,
            missing_field_labels=tuple(field.label_zh or field.field_code for field in missing_reply_fields),
            priority_question=priority_question,
        )
        if conflict_question is not None and priority_question is None:
            question_id = None
            question_text = conflict_question
            question_kind = "CONFLICT"
        else:
            question_id = (
                priority_question[0]
                if priority_question
                else (selection.main.question_id if selection else None)
            )
            question_text = (
                priority_question[1] if priority_question else (selection.main.text_zh if selection else None)
            )
        ledger = self.context_builder.build(
            tenant_id=session.tenant_id,
            session_id=session.id,
            next_question=question_text,
        )
        references = {ref.display_no for ref in pipeline.proposal.requirement_references}
        ledger_items = sorted(
            [*ledger.confirmed, *ledger.open_items],
            key=lambda item: (item.display_no not in references, item.display_no),
        )[:5]
        confirmed_items = tuple(
            ReplyLedgerItem(display_no=item.display_no, title=item.title, status=item.status)
            for item in ledger_items
            if item.status == "CONFIRMED"
        )
        open_items = tuple(
            ReplyLedgerItem(display_no=item.display_no, title=item.title, status=item.status)
            for item in ledger_items
            if item.status != "CONFIRMED"
        )
        consecutive_off_topic = self._consecutive_redirect_count(session)
        topic_anchor = None
        if selection is not None:
            topic_anchor = DIMENSION_LABELS_ZH.get(selection.main.dimension_code)
        elif ledger_items:
            topic_anchor = ledger_items[0].title
        generation = AssistantReplyGenerationRequest(
            message_text=message.content_redacted,
            session_status=session.status,
            scenario_type=session.scenario_type,
            primary_intent=pipeline.proposal.primary_intent.value,
            secondary_intents=tuple(item.value for item in pipeline.proposal.secondary_intents),
            fields=tuple(
                ReplyField(
                    field_code=field.field_code,
                    label_zh=field.label_zh,
                    display_value=format_field_value(
                        normalized_value=field.normalized_value,
                        raw_value=field.raw_value,
                        raw_text=field.raw_text,
                        value_type=field.value_type.value,
                        unit_code=field.unit_code,
                    ),
                    raw_text=field.raw_text,
                    exact_value=self._exact_field_value(field),
                )
                for field in pipeline.fields
            ),
            missing_fields=missing_reply_fields,
            confirmed_requirements=confirmed_items,
            open_requirements=open_items,
            question_id=question_id,
            question_text=question_text,
            question_kind=question_kind,
            discrepancy=discrepancy_block,
            performed_actions=performed_actions,
            consecutive_off_topic=consecutive_off_topic,
            topic_anchor=topic_anchor,
        )
        request = AssistantReplyRequest(
            generation=generation,
            intents=frozenset(intent.value for intent in intents),
            fallback_reply=fallback,
            allowed_values=tuple(
                (field.field_code, self._exact_field_value(field)) for field in pipeline.fields
            ),
            allowed_requirement_display_nos=tuple(item.display_no for item in ledger_items),
        )
        outcome = self.reply_service.compose(request)
        reply_latency_ms = sum(attempt.latency_ms for attempt in outcome.attempts)
        record_reply(
            source=outcome.source,
            fallback=outcome.fallback_used,
            validation_error=outcome.validation_error,
            dlp_blocked=outcome.dlp_blocked,
            latency_ms=reply_latency_ms,
        )
        logger.info(
            "reply.composed",
            session_id=str(session.id),
            message_id=str(message.id),
            source=outcome.source,
            fallback=outcome.fallback_used,
            attempts=len(outcome.attempts),
            latency_ms=reply_latency_ms,
            validation_error=outcome.validation_error,
            dlp_blocked=outcome.dlp_blocked,
        )
        for attempt in outcome.attempts:
            self._record_llm_call(
                tenant_id=session.tenant_id,
                message_id=message.id,
                analysis_id=analysis.id,
                provider=attempt.provider,
                model=attempt.model,
                prompt_version=f"{outcome.prompt_code}/{attempt.prompt_version}",
                prompt_hash=attempt.prompt_hash,
                schema_version=attempt.schema_version,
                input_tokens=attempt.input_tokens,
                output_tokens=attempt.output_tokens,
                latency_ms=attempt.latency_ms,
                status=attempt.status,
                error_code=attempt.error_code,
            )
        if outcome.fallback_used:
            self.audit.record(
                tenant_id=session.tenant_id,
                actor_user_id=message.actor_user_id,
                action="reply.fallback",
                resource_type="MESSAGE",
                resource_id=message.id,
                after={
                    "reason": outcome.validation_error or "LLM_FAILED",
                    "attempts": len(outcome.attempts),
                    "dlp_blocked": outcome.dlp_blocked,
                },
            )
        if outcome.text is None:
            return
        self._mark_asked_if_needed(
            session=session,
            selection=selection,
            conflict_question=conflict_question,
            outcome=outcome,
        )
        order = self.sessions.allocate_message_order(session)
        assistant = Message(
            tenant_id=session.tenant_id,
            session_id=session.id,
            input_seq=None,
            message_order=order,
            sender_type=SenderType.ASSISTANT.value,
            content_redacted=outcome.text,
            content_status=outcome.content_status,
            processing_status=MessageProcessingStatus.COMPLETED.value,
            accepted_at=datetime.now(UTC),
            processed_at=datetime.now(UTC),
        )
        self.messages.session.add(assistant)
        self.messages.session.flush()
        self.events.emit(
            session,
            "agent.message.completed",
            {"message_id": str(assistant.id), "content": outcome.text},
        )

    def _complete_message(
        self, session: Session, message: Message, job: ProcessingJob, now: datetime
    ) -> None:
        message.processing_status = MessageProcessingStatus.COMPLETED.value
        message.processed_at = now
        job.status = "SUCCEEDED"
        job.finished_at = now
        if message.input_seq == session.next_process_input_seq:
            session.next_process_input_seq = session.next_process_input_seq + 1
        session.processing_blocked_message_id = None
        session.processing_block_reason = None
        self.sessions.touch(session)
        self.events.emit(
            session,
            "message.processing",
            {"message_id": str(message.id), "stage": MessageProcessingStatus.COMPLETED.value},
        )

    # =====================================================================
    # Failure path (new transaction)
    # =====================================================================
    def record_failure(
        self,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        error_code: str,
        retryable: bool,
        provider_info: tuple[str, str, str, str] | None = None,
    ) -> ProcessOutcome:
        message = self.messages.get(tenant_id, message_id)
        if message is None:
            return ProcessOutcome(status=ProcessStatus.FAILED_FINAL, error_code=error_code)
        session = self.sessions.get(tenant_id, session_id)
        job = self.jobs.by_message_and_type(tenant_id, message_id, "DRAIN_SESSION")
        attempts = (job.attempts if job else 0) + 1
        max_attempts = job.max_attempts if job else self.max_attempts
        final = (not retryable) or attempts >= max_attempts
        status = (
            MessageProcessingStatus.FAILED_FINAL.value if final else MessageProcessingStatus.RETRY_WAIT.value
        )
        message.processing_status = status
        message.error_code = error_code
        if job is not None:
            job.status = "FAILED_FINAL" if final else "RETRY_WAIT"
            job.attempts = attempts
            job.last_error_code = error_code
            job.finished_at = datetime.now(UTC) if final else None
        provider, model, prompt_version, prompt_hash = provider_info or (
            "unknown",
            "unknown",
            "unknown",
            "unknown",
        )
        attempt_no = self.analyses.next_attempt_no(tenant_id, message_id)
        analysis = MessageAnalysis(
            tenant_id=tenant_id,
            message_id=message_id,
            attempt_no=attempt_no,
            analysis_status=AnalysisStatus.FAILED.value,
            schema_version="1.0",
            primary_intent=None,
            secondary_intents_json=[],
            proposal_json={},
            model_provider=provider,
            model_name=model,
            prompt_version=prompt_version,
            prompt_hash=prompt_hash,
            base_session_revision=session.revision if session else 1,
            error_code=error_code,
        )
        self.analyses.add(analysis)
        self._record_llm_call(
            tenant_id=tenant_id,
            message_id=message_id,
            analysis_id=analysis.id,
            provider=provider,
            model=model,
            prompt_version=prompt_version,
            prompt_hash=prompt_hash,
            schema_version="1.0",
            input_tokens=None,
            output_tokens=None,
            latency_ms=None,
            status="FAILED",
            error_code=error_code,
        )
        if session is not None:
            if final:
                session.processing_blocked_message_id = message_id
                session.processing_block_reason = error_code
            self.events.emit(
                session,
                "processing.failed",
                {
                    "message_id": str(message_id),
                    "error_code": error_code,
                    "retryable": not final,
                },
            )
        return ProcessOutcome(
            status=ProcessStatus.FAILED_FINAL if final else ProcessStatus.RETRY_WAIT,
            error_code=error_code,
        )
