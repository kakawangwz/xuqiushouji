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

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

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
from roster_agent.application.services.requirement_service import RequirementService
from roster_agent.application.services.response_composer import ResponseComposer
from roster_agent.application.services.session_lease import LeaseHandle, SessionLeaseService
from roster_agent.domain.catalog import CRITICAL_FIELD_CODES, get_catalog
from roster_agent.domain.enums import (
    AnalysisStatus,
    Intent,
    MessageProcessingStatus,
    QuestionPlanAction,
    SenderType,
    SessionStatus,
)
from roster_agent.domain.errors import DomainError, SequenceBlocked
from roster_agent.domain.session.policies import SessionEvent, resolve_transition
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.db.models.analysis import ExtractedField, MessageAnalysis
from roster_agent.infrastructure.db.models.job import LlmCall, ProcessingJob
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.job_repository import JobRepository
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository
from roster_agent.infrastructure.observability.logging import get_logger
from roster_agent.infrastructure.observability.metrics import record_reply

logger = get_logger(__name__)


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

        changed: set[uuid.UUID] = set()
        for command in pipeline.commands:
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
                requirement = self.requirements.capture_dimension(
                    session=session,
                    message=message,
                    analysis=analysis,
                    fields=rows,
                    target=target,
                )
                changed.add(requirement.id)
                self.question_plans.update_coverage(
                    session,
                    dimension_code=command.dimension,
                    covered_fields={item.field_code for item in command.fields},
                    critical_fields=CRITICAL_FIELD_CODES,
                )
            elif command.kind is CommandKind.DEFER_DIMENSION and command.dimension is not None:
                node_ids = [
                    node.question_id
                    for node in self.question_plans.nodes.for_dimension(
                        tenant_id, session.id, command.dimension.value
                    )
                ]
                if node_ids:
                    self.question_plans.apply_action(
                        session,
                        action=QuestionPlanAction.DEFER,
                        question_ids=node_ids,
                        expected_plan_revision=session.question_plan_revision,
                        reason="用户表示稍后再谈",
                    )
            elif command.kind is CommandKind.PAUSE_LISTEN:
                self._enter_listening(session)

        if changed:
            self.conflicts.detect_for_session(session, changed_requirement_ids=changed)
            external_confirmation = "EXTERNAL_CONFIRMATION_REQUIRED" in pipeline.proposal.risk_flags
            for requirement_id in changed:
                requirement = self.requirements.load_for_worker(tenant_id, requirement_id)
                if requirement is not None:
                    self.follow_ups.ensure_authority_follow_up(session, requirement)
                    if external_confirmation:
                        self.follow_ups.ensure_external_confirmation(
                            session, requirement, role=None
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

    def _enter_listening(self, session: Session) -> None:
        current = SessionStatus(session.status)
        if current is SessionStatus.COLLECTING:
            new_status = resolve_transition(current, SessionEvent.START_LISTENING)
            session.status = new_status.value
            self.sessions.bump_revision(session)
            self.events.emit(
                session,
                "session.state_changed",
                {
                    "old_state": current.value,
                    "new_state": new_status.value,
                    "session_revision": session.revision,
                },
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

    def _compose_and_send(
        self,
        *,
        session: Session,
        message: Message,
        analysis: MessageAnalysis,
        pipeline: Any,
        changed_count: int,
    ) -> None:
        conflict_question = self.conflicts.open_conflict_question(session)
        selection = self.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
        intents = set(pipeline.proposal.all_intents())
        missing_reply_fields = self._missing_reply_fields(selection)
        fallback = self.composer.compose(
            session_status=session.status,
            intents=intents,
            selection=selection,
            captured_count=changed_count,
            conflict_question=conflict_question,
            missing_field_labels=tuple(
                field.label_zh or field.field_code for field in missing_reply_fields
            ),
        )
        ledger = self.context_builder.build(
            tenant_id=session.tenant_id,
            session_id=session.id,
            next_question=selection.main.text_zh if selection else None,
        )
        generation = AssistantReplyGenerationRequest(
            message_text=message.content_redacted,
            session_status=session.status,
            scenario_type=session.scenario_type,
            primary_intent=pipeline.proposal.primary_intent.value,
            secondary_intents=tuple(item.value for item in pipeline.proposal.secondary_intents),
            operation_types=self._operation_types(intents),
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
                )
                for field in pipeline.fields
            ),
            missing_fields=missing_reply_fields,
            ambiguities=tuple(
                f"{item.dimension.value}/{item.field_code}: {item.reason}"
                for item in pipeline.proposal.ambiguities
            ),
            risk_flags=tuple(pipeline.proposal.risk_flags),
            confirmed_requirements=tuple(
                ReplyLedgerItem(
                    display_no=item.display_no,
                    title=item.title,
                    status=item.status,
                )
                for item in ledger.confirmed
            ),
            open_requirements=tuple(
                ReplyLedgerItem(
                    display_no=item.display_no,
                    title=item.title,
                    status=item.status,
                )
                for item in ledger.open_items
            ),
            question_id=selection.main.question_id if selection else None,
            question_text=selection.main.text_zh if selection else None,
            related_question_texts=tuple(
                item.text_zh for item in selection.related if item.text_zh
            )
            if selection
            else (),
            captured_count=changed_count,
        )
        request = AssistantReplyRequest(
            generation=generation,
            intents=frozenset(intent.value for intent in intents),
            fallback_reply=fallback,
            allowed_values=tuple(
                (
                    field.field_code,
                    str(
                        field.normalized_value
                        if field.normalized_value is not None
                        else field.raw_value
                        if field.raw_value is not None
                        else field.raw_text
                    ),
                )
                for field in pipeline.fields
            ),
            allowed_requirement_display_nos=tuple(
                item.display_no for item in (*ledger.confirmed, *ledger.open_items)
            ),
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
                prompt_version=f"assistant_reply/{attempt.prompt_version}",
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

    @staticmethod
    def _operation_types(intents: set[Intent]) -> tuple[str, ...]:
        mapping = {
            Intent.ADD_REQUIREMENT: "CREATE",
            Intent.MODIFY_REQUIREMENT: "UPDATE",
            Intent.WITHDRAW_REQUIREMENT: "WITHDRAW",
            Intent.CONFIRM_REQUIREMENT: "CONFIRM_SUGGESTION",
            Intent.DEFER: "DEFER",
            Intent.SKIP: "SKIP",
            Intent.PAUSE_LISTEN: "LISTEN",
            Intent.REPORT: "REPORT_SUGGESTION",
        }
        return tuple(sorted({mapping[intent] for intent in intents if intent in mapping}))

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
