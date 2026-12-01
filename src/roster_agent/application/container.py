"""Composition root shared by the API and the worker.

Everything is constructed from one SQLAlchemy ``Session`` so a request/task is a
single unit of work.  Optional dependencies (LLM provider, dispatcher, notifier)
are injected so tests can swap them without monkeypatching.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session as OrmSession

from roster_agent.application.ports import NullDispatcher, TaskDispatcher
from roster_agent.application.services.agent_orchestrator import AgentOrchestrator
from roster_agent.application.services.analysis_correction_service import (
    AnalysisCorrectionService,
)
from roster_agent.application.services.analysis_feedback_service import (
    AnalysisFeedbackService,
)
from roster_agent.application.services.analysis_query_service import AnalysisQueryService
from roster_agent.application.services.assistant_reply_service import AssistantReplyService
from roster_agent.application.services.authority_service import AuthorityService
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.conflict_semantic import SemanticConflictAdapter
from roster_agent.application.services.conflict_service import ConflictService
from roster_agent.application.services.context_builder import ContextBuilder
from roster_agent.application.services.emergency_access_service import EmergencyAccessService
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.evidence_service import EvidenceService
from roster_agent.application.services.follow_up_service import FollowUpService
from roster_agent.application.services.intent_field_analyzer import IntentFieldAnalyzer
from roster_agent.application.services.message_service import MessageService
from roster_agent.application.services.question_plan_service import QuestionPlanService
from roster_agent.application.services.report_service import ReportService
from roster_agent.application.services.requirement_service import RequirementService
from roster_agent.application.services.response_composer import ResponseComposer
from roster_agent.application.services.retention_service import RetentionService
from roster_agent.application.services.session_lease import SessionLeaseService
from roster_agent.application.services.session_service import SessionService
from roster_agent.config.settings import Settings, get_settings
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.audit_repository import (
    AuditRepository,
    DeletionRequestRepository,
)
from roster_agent.infrastructure.db.repositories.conflict_repository import ConflictRepository
from roster_agent.infrastructure.db.repositories.emergency_repository import (
    EmergencyAccessRepository,
)
from roster_agent.infrastructure.db.repositories.evidence_repository import (
    EvidenceRepository,
    FollowUpRepository,
)
from roster_agent.infrastructure.db.repositories.job_repository import (
    JobRepository,
    LeaseRepository,
    OutboxRepository,
    SessionEventRepository,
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
from roster_agent.infrastructure.llm.base import LLMProvider
from roster_agent.infrastructure.llm.prompt_manager import PromptManager
from roster_agent.infrastructure.llm.providers.mock import MockProvider
from roster_agent.infrastructure.llm.reply_generator import LlmAssistantReplyGenerator
from roster_agent.infrastructure.privacy.reply_scanner import DLPReplyTextScanner
from roster_agent.infrastructure.queue.notifier import NullNotifier
from roster_agent.infrastructure.report.renderer import ReportRenderer


@dataclass
class Services:
    db: OrmSession
    settings: Settings
    references: ReferenceRepository
    sessions: SessionRepository
    messages: MessageRepository
    analyses: AnalysisRepository
    requirements: RequirementRepository
    evidences: EvidenceRepository
    follow_ups: FollowUpRepository
    conflicts: ConflictRepository
    nodes: QuestionNodeRepository
    reports: ReportRepository
    jobs: JobRepository
    leases: LeaseRepository
    audit_repo: AuditRepository
    deletions: DeletionRequestRepository
    events: EventService
    audit: AuditService
    authz: AuthorizationService
    auth: AuthService
    question_plans: QuestionPlanService
    evidence_service: EvidenceService
    requirement_service: RequirementService
    session_service: SessionService
    message_service: MessageService
    analysis_query: AnalysisQueryService
    analysis_correction: AnalysisCorrectionService
    analysis_feedback: AnalysisFeedbackService
    authority: AuthorityService
    conflict_service: ConflictService
    conflict_semantic: SemanticConflictAdapter
    follow_up_service: FollowUpService
    report_service: ReportService
    retention: RetentionService
    emergency_access: EmergencyAccessService
    lease_service: SessionLeaseService
    orchestrator: AgentOrchestrator | None


def build_services(
    db: OrmSession,
    *,
    settings: Settings | None = None,
    notifier: Any | None = None,
    dispatcher: TaskDispatcher | None = None,
    llm_provider: LLMProvider | None = None,
    with_orchestrator: bool = False,
) -> Services:
    settings = settings or get_settings()
    notifier = notifier or NullNotifier()
    dispatcher = dispatcher or NullDispatcher()

    references = ReferenceRepository(db)
    sessions = SessionRepository(db)
    messages = MessageRepository(db)
    analyses = AnalysisRepository(db)
    requirements = RequirementRepository(db)
    evidences = EvidenceRepository(db)
    follow_ups = FollowUpRepository(db)
    conflicts = ConflictRepository(db)
    nodes = QuestionNodeRepository(db)
    reports = ReportRepository(db)
    jobs = JobRepository(db)
    leases = LeaseRepository(db)
    audit_repo = AuditRepository(db)
    deletions = DeletionRequestRepository(db)
    emergency_requests = EmergencyAccessRepository(db)

    events = EventService(
        sessions=sessions,
        events=SessionEventRepository(db),
        outbox=OutboxRepository(db),
        notifier=notifier,
    )
    audit = AuditService(audit_repo)
    authz = AuthorizationService()
    auth = AuthService(settings, references)
    question_plans = QuestionPlanService(sessions=sessions, nodes=nodes)
    evidence_service = EvidenceService(evidences)
    requirement_service = RequirementService(
        requirements=requirements,
        evidences=evidences,
        follow_ups=follow_ups,
        conflicts=conflicts,
        evidence_service=evidence_service,
        events=events,
        audit=audit,
        authz=authz,
    )
    session_service = SessionService(
        sessions=sessions,
        references=references,
        messages=messages,
        requirements=requirements,
        reports=reports,
        nodes=nodes,
        question_plans=question_plans,
        events=events,
        audit=audit,
        authz=authz,
        requirement_summaries=requirement_service.summaries,
    )
    message_service = MessageService(
        sessions=sessions,
        messages=messages,
        jobs=jobs,
        events=events,
        audit=audit,
        authz=authz,
        dlp=_dlp(settings),
        dispatcher=dispatcher,
        max_chars=settings.msg_max_chars,
    )
    analysis_query = AnalysisQueryService(
        analyses=analyses,
        messages=messages,
        sessions=sessions,
        requirements=requirements,
        authz=authz,
    )
    analysis_correction = AnalysisCorrectionService(
        analyses=analyses,
        messages=messages,
        sessions=sessions,
        requirements=requirements,
        requirement_service=requirement_service,
        events=events,
        authz=authz,
        audit=audit,
    )
    analysis_feedback = AnalysisFeedbackService(
        analyses=analyses, messages=messages, sessions=sessions, authz=authz
    )
    authority = AuthorityService(requirement_service)
    conflict_service = ConflictService(
        conflicts=conflicts,
        requirements=requirements,
        evidences=evidences,
        events=events,
        audit=audit,
        authz=authz,
    )
    conflict_semantic = SemanticConflictAdapter(conflicts)
    follow_up_service = FollowUpService(follow_ups=follow_ups, requirements=requirements, authz=authz)
    report_service = ReportService(
        sessions=sessions,
        messages=messages,
        requirements=requirements,
        analyses=analyses,
        evidences=evidences,
        follow_ups=follow_ups,
        conflicts=conflicts,
        nodes=nodes,
        reports=reports,
        references=references,
        events=events,
        audit=audit,
        authz=authz,
        renderer=ReportRenderer(),
        dispatcher=dispatcher,
    )
    retention = RetentionService(deletions=deletions, events=events, audit=audit, authz=authz)
    emergency_access = EmergencyAccessService(
        requests=emergency_requests,
        sessions=sessions,
        requirements=requirements,
        reports=reports,
        session_service=session_service,
        requirement_service=requirement_service,
        report_service=report_service,
        audit=audit,
        authz=authz,
    )
    lease_service = SessionLeaseService(leases)

    orchestrator: AgentOrchestrator | None = None
    if with_orchestrator:
        provider = llm_provider or _provider(settings)
        reply_service = AssistantReplyService(
            generator=LlmAssistantReplyGenerator(
                provider=provider,
                prompt_manager=PromptManager(),
            ),
            scanner=DLPReplyTextScanner(_dlp(settings)),
            enabled=settings.assistant_reply_enabled,
            timeout_seconds=settings.assistant_reply_timeout_seconds,
            max_attempts=settings.assistant_reply_max_attempts,
        )
        orchestrator = AgentOrchestrator(
            sessions=sessions,
            messages=messages,
            analyses=analyses,
            jobs=jobs,
            requirements=requirement_service,
            conflicts=conflict_service,
            follow_ups=follow_up_service,
            question_plans=question_plans,
            context_builder=ContextBuilder(
                sessions=sessions,
                messages=messages,
                requirements=requirements,
                recent_turns=settings.context_recent_turns,
            ),
            analyzer=IntentFieldAnalyzer(
                provider=provider,
                prompt_manager=PromptManager(),
                timeout_seconds=settings.llm_timeout_seconds,
            ),
            composer=ResponseComposer(),
            reply_service=reply_service,
            events=events,
            lease=lease_service,
            audit=audit,
            authz=authz,
            max_attempts=3,
        )

    return Services(
        db=db,
        settings=settings,
        references=references,
        sessions=sessions,
        messages=messages,
        analyses=analyses,
        requirements=requirements,
        evidences=evidences,
        follow_ups=follow_ups,
        conflicts=conflicts,
        nodes=nodes,
        reports=reports,
        jobs=jobs,
        leases=leases,
        audit_repo=audit_repo,
        deletions=deletions,
        events=events,
        audit=audit,
        authz=authz,
        auth=auth,
        question_plans=question_plans,
        evidence_service=evidence_service,
        requirement_service=requirement_service,
        session_service=session_service,
        message_service=message_service,
        analysis_query=analysis_query,
        analysis_correction=analysis_correction,
        analysis_feedback=analysis_feedback,
        authority=authority,
        conflict_service=conflict_service,
        conflict_semantic=conflict_semantic,
        follow_up_service=follow_up_service,
        report_service=report_service,
        retention=retention,
        emergency_access=emergency_access,
        lease_service=lease_service,
        orchestrator=orchestrator,
    )


def _dlp(settings: Settings):
    from roster_agent.infrastructure.privacy.dlp import DLPGuard

    return DLPGuard(ruleset_version=settings.dlp_ruleset_version, enforcement=settings.dlp_enforcement)


def _provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "http" and settings.llm_http_endpoint:
        from roster_agent.infrastructure.llm.providers.http import HttpProvider

        return HttpProvider(
            endpoint=settings.llm_http_endpoint,
            api_key=settings.llm_http_api_key,
            model=settings.llm_http_model,
            timeout_seconds=settings.llm_timeout_seconds,
            response_format=settings.llm_response_format,
            max_tokens=settings.llm_max_tokens,
        )
    return MockProvider()
