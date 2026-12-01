"""ORM -> API DTO mapping.

Routers stay thin; every response exposes ``requirement_type``, ``status`` and
``authority_status`` as separate fields (constitution II).
"""

from __future__ import annotations

from typing import Any

from roster_agent.application.dto.api_models import (
    ConflictDto,
    ConflictParticipantDto,
    EvidenceDto,
    FollowUpDto,
    MessageDto,
    QuestionMissingFieldDto,
    QuestionNodeDto,
    QuestionPlanResponse,
    ReportSummary,
    RequirementDetailDto,
    RequirementFieldDto,
    RequirementSummaryDto,
    RequirementVersionDto,
    SessionDetail,
    SessionSummary,
)
from roster_agent.application.services.field_display import format_field_value
from roster_agent.domain.catalog import get_catalog
from roster_agent.domain.enums import DIMENSION_LABELS_ZH, DimensionCode, ScenarioType, SessionStatus
from roster_agent.domain.question_plan.planner import ordered_missing_fields
from roster_agent.infrastructure.db.models.conflict import Conflict, ConflictRequirement
from roster_agent.infrastructure.db.models.evidence import Evidence, FollowUp
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.models.question_plan import SessionQuestionNode
from roster_agent.infrastructure.db.models.report import ReportSnapshot
from roster_agent.infrastructure.db.models.requirement import (
    AuthorityVerification,
    Requirement,
    RequirementConfirmation,
    RequirementFieldValue,
    RequirementStatusHistory,
    RequirementVersion,
)
from roster_agent.infrastructure.db.models.session import Session


def session_summary(row: Session, *, latest_report_version: int | None = None) -> SessionSummary:
    return SessionSummary(
        session_id=str(row.id),
        title=row.title,
        status=SessionStatus(row.status),
        scenario_type=ScenarioType(row.scenario_type),
        template_code=row.template_code,
        template_version=row.template_version,
        revision=row.revision,
        question_plan_revision=row.question_plan_revision,
        created_at=row.created_at,
        updated_at=row.updated_at,
        closed_at=row.closed_at,
        latest_report_version=latest_report_version,
    )


def session_detail(row: Session, *, latest_report_version: int | None = None) -> SessionDetail:
    return SessionDetail(
        **session_summary(row, latest_report_version=latest_report_version).model_dump(),
        created_by=str(row.created_by),
        declared_business_role=row.declared_business_role,
        scope=row.scope_json or {},
        next_input_seq=row.next_input_seq,
        next_process_input_seq=row.next_process_input_seq,
        processing_blocked_message_id=(
            str(row.processing_blocked_message_id) if row.processing_blocked_message_id else None
        ),
        processing_block_reason=row.processing_block_reason,
    )


def message_dto(row: Message) -> MessageDto:
    return MessageDto(
        message_id=str(row.id),
        session_id=str(row.session_id),
        sender_type=row.sender_type,
        input_seq=row.input_seq,
        message_order=row.message_order,
        content_redacted=row.content_redacted,
        content_status=row.content_status,
        processing_status=row.processing_status,
        error_code=row.error_code,
        accepted_at=row.accepted_at,
        processed_at=row.processed_at,
    )


def field_dto(row: RequirementFieldValue) -> RequirementFieldDto:
    catalog = get_catalog()
    definition = catalog.get(row.field_code) if row.field_code in catalog else None
    return RequirementFieldDto(
        field_code=row.field_code,
        label_zh=definition.label_zh if definition else None,
        raw_value=row.raw_value_json,
        normalized_value=row.normalized_value_json,
        display_value=format_field_value(
            normalized_value=row.normalized_value_json,
            raw_value=row.raw_value_json,
            value_type=row.value_type,
            unit_code=row.unit_code,
        ),
        value_type=row.value_type,  # type: ignore[arg-type]
        unit_code=row.unit_code,
        scope=row.scope_json or {},
        constraint_type=row.constraint_type,  # type: ignore[arg-type]
        field_status=row.field_status,
        critical=bool(definition.critical) if definition else False,
    )


def requirement_summary(
    row: Requirement,
    *,
    version_no: int,
    title: str,
    constraint_type: str,
    priority: str | None,
    priority_status: str | None,
    evidence_count: int = 0,
    open_conflict_count: int = 0,
    source_quote: str | None = None,
    source_message_id: str | None = None,
) -> RequirementSummaryDto:
    return RequirementSummaryDto(
        requirement_id=str(row.id),
        display_no=row.display_no,
        title=title,
        requirement_type=row.requirement_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        authority_status=row.authority_status,  # type: ignore[arg-type]
        dimension_code=row.dimension_code,  # type: ignore[arg-type]
        constraint_type=constraint_type,  # type: ignore[arg-type]
        priority=priority,
        priority_status=priority_status,  # type: ignore[arg-type]
        version_no=version_no,
        updated_at=row.updated_at,
        evidence_count=evidence_count,
        open_conflict_count=open_conflict_count,
        source_quote=source_quote,
        source_message_id=source_message_id,
    )


def requirement_detail(
    *,
    summary: RequirementSummaryDto,
    description: str,
    scope: dict[str, Any],
    withdrawn_at: Any,
    created_at: Any,
    fields: list[RequirementFieldValue],
    evidences: list[Evidence],
    versions: list[RequirementVersion],
    fields_by_version: dict[int, list[RequirementFieldValue]],
    status_history: list[RequirementStatusHistory],
    confirmations: list[RequirementConfirmation],
    verifications: list[AuthorityVerification],
    conflicts: list[tuple[Conflict, list[ConflictRequirement]]],
    follow_ups: list[FollowUp],
) -> RequirementDetailDto:
    return RequirementDetailDto(
        **summary.model_dump(),
        description=description,
        scope=scope or {},
        withdrawn_at=withdrawn_at,
        created_at=created_at,
        fields=[field_dto(f) for f in fields],
        evidences=[
            EvidenceDto(
                evidence_id=str(e.id),
                evidence_type=e.evidence_type,
                source_message_id=str(e.source_message_id) if e.source_message_id else None,
                source_analysis_id=str(e.source_analysis_id) if e.source_analysis_id else None,
                source_extracted_field_id=(
                    str(e.source_extracted_field_id) if e.source_extracted_field_id else None
                ),
                source_start_utf16=e.source_start_utf16,
                source_end_utf16=e.source_end_utf16,
                quote_redacted=e.quote_redacted,
                actor_user_id=str(e.actor_user_id) if e.actor_user_id else None,
                created_at=e.created_at,
            )
            for e in evidences
        ],
        versions=[version_dto(v, fields_by_version.get(v.version_no, [])) for v in versions],
        status_history=[
            {
                "version_no": h.version_no,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "reason_code": h.reason_code,
                "actor_type": h.actor_type,
                "actor_user_id": str(h.actor_user_id) if h.actor_user_id else None,
                "source_message_id": str(h.source_message_id) if h.source_message_id else None,
                "created_at": h.created_at,
            }
            for h in status_history
        ],
        confirmations=[
            {
                "version_no": c.version_no,
                "confirmed_by": str(c.confirmed_by),
                "confirmation_method": c.confirmation_method,
                "confirmation_note": c.confirmation_note,
                "created_at": c.created_at,
            }
            for c in confirmations
        ],
        authority_verifications=[
            {
                "verification_id": str(v.id),
                "version_no": v.version_no,
                "verifier_user_id": str(v.verifier_user_id),
                "verifier_role": v.verifier_role,
                "source_reference": v.source_reference_json,
                "scope": v.scope_json,
                "effective_from": v.effective_from,
                "effective_to": v.effective_to,
                "verification_result": v.verification_result,
                "note": v.note,
                "created_at": v.created_at,
            }
            for v in verifications
        ],
        conflicts=[conflict_dto(c, link).model_dump() for c, link in conflicts],
        follow_ups=[
            follow_up_dto(f, requirement_display_no=summary.display_no).model_dump() for f in follow_ups
        ],
    )


def version_dto(row: RequirementVersion, fields: list[RequirementFieldValue]) -> RequirementVersionDto:
    return RequirementVersionDto(
        version_no=row.version_no,
        title=row.title,
        description=row.description,
        scope=row.scope_json or {},
        constraint_type=row.constraint_type,  # type: ignore[arg-type]
        priority=row.priority,
        priority_status=row.priority_status,  # type: ignore[arg-type]
        change_type=row.change_type,
        change_reason=row.change_reason,
        source_message_id=str(row.source_message_id) if row.source_message_id else None,
        changed_by=str(row.changed_by) if row.changed_by else None,
        created_at=row.created_at,
        fields=[field_dto(f) for f in fields],
    )


def conflict_dto(row: Conflict, links: list[ConflictRequirement]) -> ConflictDto:
    return ConflictDto(
        conflict_id=str(row.id),
        session_id=str(row.session_id),
        conflict_type=row.conflict_type,  # type: ignore[arg-type]
        rule_code=row.rule_code,
        impact_level=row.impact_level,  # type: ignore[arg-type]
        detector_type=row.detector_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        description=row.description,
        resolution_question=row.resolution_question,
        resolution_summary=row.resolution_summary,
        resolved_by=str(row.resolved_by) if row.resolved_by else None,
        resolved_at=row.resolved_at,
        created_at=row.created_at,
        participants=[
            ConflictParticipantDto(
                requirement_id=str(link.requirement_id),
                display_no="",  # filled by the caller when available
                version_no=link.requirement_version_no,
                title="",
                status_before_conflict=link.status_before_conflict,  # type: ignore[arg-type]
                evidence_id=str(link.evidence_id) if link.evidence_id else None,
            )
            for link in links
        ],
    )


def follow_up_dto(row: FollowUp, *, requirement_display_no: str | None = None) -> FollowUpDto:
    return FollowUpDto(
        follow_up_id=str(row.id),
        requirement_id=str(row.requirement_id),
        requirement_display_no=requirement_display_no,
        follow_up_type=row.follow_up_type,  # type: ignore[arg-type]
        todo=row.todo,
        responsible_role=row.responsible_role,
        owner_user_id=str(row.owner_user_id) if row.owner_user_id else None,
        due_date=row.due_date,
        dependency_material=row.dependency_material,
        status=row.status,  # type: ignore[arg-type]
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def question_plan_response(
    *,
    plan_revision: int,
    nodes: list[SessionQuestionNode],
    next_question_id: str | None,
    next_question_text: str | None,
) -> QuestionPlanResponse:
    catalog = get_catalog()
    node_dtos: list[QuestionNodeDto] = []
    for node in nodes:
        coverage = node.answer_coverage_json or {}
        expected = tuple(coverage.get("expected_fields", []))
        required = tuple(coverage.get("required_fields", expected)) or expected
        covered = set(coverage.get("covered_fields", []))
        missing = ordered_missing_fields(required, expected, covered)
        node_dtos.append(
            QuestionNodeDto(
                question_id=node.question_id,
                dimension_code=node.dimension_code,  # type: ignore[arg-type]
                dimension_label=DIMENSION_LABELS_ZH.get(
                    DimensionCode(node.dimension_code), node.dimension_code
                ),
                status=node.status,  # type: ignore[arg-type]
                priority=node.priority,
                position=node.position,
                coverage=coverage,
                missing_fields=[
                    QuestionMissingFieldDto(
                        field_code=code,
                        label_zh=(
                            catalog.get(code).label_zh if code in catalog else code
                        ),
                    )
                    for code in missing
                ],
                partial=bool(coverage.get("partial", False)),
                follow_up_asks=int(coverage.get("follow_up_asks", 0)),
            )
        )
    return QuestionPlanResponse(
        plan_revision=plan_revision,
        nodes=node_dtos,
        next_question_id=next_question_id,
        next_question_text=next_question_text,
    )


def report_summary(
    row: ReportSnapshot, *, unresolved_total: int = 0, collection_complete: bool = True
) -> ReportSummary:
    return ReportSummary(
        report_id=str(row.id),
        session_id=str(row.session_id),
        report_type=row.report_type,  # type: ignore[arg-type]
        report_version=row.report_version,
        snapshot_revision=row.snapshot_revision,
        snapshot_hash=row.snapshot_hash,
        content_hash=row.content_hash,
        status=row.status,
        generated_by=str(row.generated_by),
        generated_at=row.created_at,
        unresolved_total=unresolved_total,
        collection_complete=collection_complete,
    )
