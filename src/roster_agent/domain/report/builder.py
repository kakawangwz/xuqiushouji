"""Report snapshot builder (FR-028~FR-033, constitution VI).

The builder is a pure function over an immutable input.  It never calls an LLM,
never reads the database and never mutates its inputs.  Identical input plus
identical ``snapshot_revision`` yields byte-identical JSON, which is what makes
``snapshot_hash`` / ``content_hash`` meaningful.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from roster_agent.domain.catalog import CRITICAL_FIELD_CODES
from roster_agent.domain.enums import (
    DIMENSION_LABELS_ZH,
    AuthorityStatus,
    ConflictStatus,
    ConflictType,
    DimensionCode,
    FollowUpStatus,
    FollowUpType,
    ImpactLevel,
    PriorityStatus,
    RequirementStatus,
    RequirementType,
)
from roster_agent.domain.requirement.transitions import ACTIVE_STATUSES

SNAPSHOT_SCHEMA_VERSION = "1.0"

#: Report section order (FR-030).
REPORT_STATUS_ORDER: tuple[RequirementStatus, ...] = (
    RequirementStatus.CONFIRMED,
    RequirementStatus.TO_CONFIRM,
    RequirementStatus.TO_CLARIFY,
    RequirementStatus.FOLLOW_UP,
    RequirementStatus.CONFLICT,
    RequirementStatus.RECORDED,
    RequirementStatus.DEFERRED,
    RequirementStatus.SKIPPED,
    RequirementStatus.NOT_APPLICABLE,
    RequirementStatus.WITHDRAWN,
)

STATUS_LABELS_ZH: dict[RequirementStatus, str] = {
    RequirementStatus.RECORDED: "已记录",
    RequirementStatus.TO_CLARIFY: "待澄清",
    RequirementStatus.TO_CONFIRM: "待确认",
    RequirementStatus.CONFIRMED: "已确认",
    RequirementStatus.FOLLOW_UP: "待跟进",
    RequirementStatus.CONFLICT: "冲突待处理",
    RequirementStatus.DEFERRED: "已延后",
    RequirementStatus.SKIPPED: "已跳过",
    RequirementStatus.NOT_APPLICABLE: "不适用",
    RequirementStatus.WITHDRAWN: "已撤回",
}

TYPE_LABELS_ZH: dict[RequirementType, str] = {
    RequirementType.PAIN_POINT: "痛点",
    RequirementType.GOAL: "目标",
    RequirementType.FUNCTIONAL: "功能",
    RequirementType.BUSINESS_RULE: "业务规则",
    RequirementType.WORKFLOW: "流程",
    RequirementType.CONSTRAINT: "约束",
    RequirementType.DATA: "数据",
    RequirementType.PERMISSION: "权限",
    RequirementType.INTEGRATION: "集成",
    RequirementType.REPORT: "报表",
    RequirementType.NFR: "非功能",
    RequirementType.ASSUMPTION: "假设",
}

AUTHORITY_LABELS_ZH: dict[AuthorityStatus, str] = {
    AuthorityStatus.NOT_REQUIRED: "无需核验",
    AuthorityStatus.TO_VERIFY: "待核验",
    AuthorityStatus.SOURCE_PROVIDED: "已提供依据",
    AuthorityStatus.AUTHORIZED_VERIFIED: "已由授权角色核验",
}

PRIORITY_STATUS_LABELS_ZH: dict[PriorityStatus, str] = {
    PriorityStatus.AI_SUGGESTED: "AI 建议（未确认）",
    PriorityStatus.USER_CONFIRMED: "用户已确认",
    PriorityStatus.PROJECT_LEAD_CONFIRMED: "项目负责人已确认",
}


@dataclass(frozen=True, slots=True)
class ReportFieldView:
    field_code: str
    label_zh: str
    value: Any
    unit_code: str | None
    scope: dict[str, Any]
    constraint_type: str
    field_status: str
    critical: bool


@dataclass(frozen=True, slots=True)
class ReportEvidenceView:
    evidence_type: str
    quote_redacted: str | None
    source_message_id: str | None
    source_start_utf16: int | None
    source_end_utf16: int | None


@dataclass(frozen=True, slots=True)
class ReportFieldChangeView:
    field_code: str
    before: Any
    after: Any


@dataclass(frozen=True, slots=True)
class ReportRequirementView:
    requirement_id: str
    display_no: str
    title: str
    description: str
    requirement_type: RequirementType
    dimension_code: DimensionCode
    status: RequirementStatus
    authority_status: AuthorityStatus
    constraint_type: str
    priority: str | None
    priority_status: PriorityStatus | None
    version_no: int
    scope: dict[str, Any]
    fields: tuple[ReportFieldView, ...] = ()
    evidences: tuple[ReportEvidenceView, ...] = ()
    updated_at: datetime | None = None
    risk_flags: tuple[str, ...] = ()
    previous_version_no: int | None = None
    change_type: str | None = None
    changed_fields: tuple[ReportFieldChangeView, ...] = ()


@dataclass(frozen=True, slots=True)
class ReportConflictView:
    conflict_id: str
    conflict_type: ConflictType
    impact_level: ImpactLevel
    status: ConflictStatus
    description: str
    requirement_display_nos: tuple[str, ...] = ()
    resolution_summary: str | None = None


@dataclass(frozen=True, slots=True)
class ReportFollowUpView:
    follow_up_id: str
    follow_up_type: FollowUpType
    todo: str
    status: FollowUpStatus
    responsible_role: str | None = None
    dependency_material: str | None = None
    requirement_display_no: str | None = None


@dataclass(frozen=True, slots=True)
class UnprocessedInputView:
    message_id: str
    input_seq: int
    processing_status: str
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class QuestionPlanView:
    dimension_code: DimensionCode
    status: str
    next_question: str | None = None


@dataclass(frozen=True, slots=True)
class ReportInput:
    session_id: str
    session_title: str
    scenario_type: str
    session_revision: int
    report_type: str
    report_version: int
    generated_at: datetime
    generated_by: str
    generated_by_display: str
    requested_after_input_seq: int
    requirements: tuple[ReportRequirementView, ...] = field(default_factory=tuple)
    conflicts: tuple[ReportConflictView, ...] = field(default_factory=tuple)
    follow_ups: tuple[ReportFollowUpView, ...] = field(default_factory=tuple)
    unprocessed_inputs: tuple[UnprocessedInputView, ...] = field(default_factory=tuple)
    question_plan: tuple[QuestionPlanView, ...] = field(default_factory=tuple)
    previous_snapshot_revision: int | None = None
    change_scope_note: str | None = None


@dataclass(frozen=True, slots=True)
class ReportDocument:
    snapshot: dict[str, Any]
    sections: dict[str, Any]
    unresolved: dict[str, Any]

    @property
    def collection_complete(self) -> bool:
        return bool(self.unresolved["is_complete"])


def iso_utc(value: datetime) -> str:
    """Serialise as UTC ISO-8601 with a trailing ``Z``; naive input is UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return iso_utc(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serialisable")


def canonical_json(payload: Any) -> str:
    return json.dumps(
        payload, default=_json_default, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sort_key(item: ReportRequirementView) -> tuple[int, str]:
    return (REPORT_STATUS_ORDER.index(item.status), item.display_no)


def _requirement_payload(item: ReportRequirementView) -> dict[str, Any]:
    return {
        "requirement_id": item.requirement_id,
        "display_no": item.display_no,
        "title": item.title,
        "description": item.description,
        "requirement_type": item.requirement_type.value,
        "requirement_type_label": TYPE_LABELS_ZH[item.requirement_type],
        "dimension_code": item.dimension_code.value,
        "dimension_label": DIMENSION_LABELS_ZH[item.dimension_code],
        "status": item.status.value,
        "status_label": STATUS_LABELS_ZH[item.status],
        "authority_status": item.authority_status.value,
        "authority_status_label": AUTHORITY_LABELS_ZH[item.authority_status],
        "constraint_type": item.constraint_type,
        "priority": item.priority,
        "priority_status": item.priority_status.value if item.priority_status else None,
        "priority_status_label": (
            PRIORITY_STATUS_LABELS_ZH[item.priority_status] if item.priority_status else None
        ),
        # AI-suggested priorities must stay visibly suggested (FR-015).
        "priority_is_suggestion": (
            item.priority_status is PriorityStatus.AI_SUGGESTED if item.priority_status else False
        ),
        "version_no": item.version_no,
        "scope": item.scope,
        "risk_flags": list(item.risk_flags),
        "previous_version_no": item.previous_version_no,
        "change_type": item.change_type,
        "changed_fields": [
            {
                "field_code": change.field_code,
                "before": change.before,
                "after": change.after,
            }
            for change in item.changed_fields
        ],
        "fields": [
            {
                "field_code": f.field_code,
                "label_zh": f.label_zh,
                "value": f.value,
                "unit_code": f.unit_code,
                "scope": f.scope,
                "constraint_type": f.constraint_type,
                "field_status": f.field_status,
                "critical": f.critical,
            }
            for f in item.fields
        ],
        "evidences": [
            {
                "evidence_type": e.evidence_type,
                "quote_redacted": e.quote_redacted,
                "source_message_id": e.source_message_id,
                "source_start_utf16": e.source_start_utf16,
                "source_end_utf16": e.source_end_utf16,
            }
            for e in item.evidences
        ],
        "updated_at": iso_utc(item.updated_at) if item.updated_at else None,
    }


def compute_unresolved(report_input: ReportInput) -> dict[str, Any]:
    open_conflicts = [c for c in report_input.conflicts if c.status is ConflictStatus.OPEN]
    open_follow_ups = [f for f in report_input.follow_ups if f.status is FollowUpStatus.OPEN]
    unconfirmed = [
        r
        for r in report_input.requirements
        if r.status in {RequirementStatus.TO_CLARIFY, RequirementStatus.TO_CONFIRM}
    ]
    failed_inputs = [u for u in report_input.unprocessed_inputs if u.processing_status == "FAILED_FINAL"]
    unresolved_total = len(open_conflicts) + len(open_follow_ups) + len(unconfirmed) + len(failed_inputs)
    return {
        "open_conflicts": [
            {"conflict_id": c.conflict_id, "impact_level": c.impact_level.value} for c in open_conflicts
        ],
        "follow_ups": [{"follow_up_id": f.follow_up_id} for f in open_follow_ups],
        "unconfirmed_requirements": [r.display_no for r in unconfirmed],
        "failed_inputs": [{"message_id": u.message_id, "input_seq": u.input_seq} for u in failed_inputs],
        "unresolved_total": unresolved_total,
        # "report generated" != "requirement collection complete" (FR-033).
        "is_complete": unresolved_total == 0,
    }


def build_report(report_input: ReportInput) -> ReportDocument:
    ordered = tuple(sorted(report_input.requirements, key=_sort_key))
    status_counts = {status.value: 0 for status in REPORT_STATUS_ORDER}
    for item in ordered:
        status_counts[item.status.value] = status_counts.get(item.status.value, 0) + 1

    active = [r for r in ordered if r.status in ACTIVE_STATUSES]
    withdrawn = [r for r in ordered if r.status is RequirementStatus.WITHDRAWN]
    critical_rows = [
        {
            "display_no": r.display_no,
            "field_code": f.field_code,
            "value": f.value,
            "unit_code": f.unit_code,
        }
        for r in ordered
        if r.status is not RequirementStatus.WITHDRAWN
        for f in r.fields
        if f.critical or f.field_code in CRITICAL_FIELD_CODES
    ]

    sections: dict[str, Any] = {
        "by_status": {
            status.value: [r for r in ordered if r.status is status] for status in REPORT_STATUS_ORDER
        },
        "active": active,
        # Withdrawn items are historical only and never counted as requirements.
        "withdrawn_appendix": withdrawn,
        "critical_fields": critical_rows,
        "conflicts_by_impact": {
            level.value: [
                c
                for c in report_input.conflicts
                if c.impact_level is level and c.status is ConflictStatus.OPEN
            ]
            for level in (ImpactLevel.HIGH, ImpactLevel.MEDIUM, ImpactLevel.LOW)
        },
        "follow_ups": report_input.follow_ups,
        "unprocessed_inputs": report_input.unprocessed_inputs,
        "question_plan": report_input.question_plan,
    }
    unresolved = compute_unresolved(report_input)

    snapshot: dict[str, Any] = {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "report": {
            "type": report_input.report_type,
            "version": report_input.report_version,
            "snapshot_revision": report_input.session_revision,
            "generated_at": iso_utc(report_input.generated_at),
            "generated_by": report_input.generated_by,
            "generated_by_display": report_input.generated_by_display,
            "requested_after_input_seq": report_input.requested_after_input_seq,
            "previous_snapshot_revision": report_input.previous_snapshot_revision,
            "change_scope_note": report_input.change_scope_note,
        },
        "session": {
            "session_id": report_input.session_id,
            "title": report_input.session_title,
            "scenario_type": report_input.scenario_type,
        },
        "status_counts": status_counts,
        "requirements": [_requirement_payload(r) for r in ordered],
        "conflicts": [
            {
                "conflict_id": c.conflict_id,
                "conflict_type": c.conflict_type.value,
                "impact_level": c.impact_level.value,
                "status": c.status.value,
                "description": c.description,
                "requirement_display_nos": list(c.requirement_display_nos),
                "resolution_summary": c.resolution_summary,
            }
            for c in report_input.conflicts
        ],
        "follow_ups": [
            {
                "follow_up_id": f.follow_up_id,
                "follow_up_type": f.follow_up_type.value,
                "todo": f.todo,
                "status": f.status.value,
                "responsible_role": f.responsible_role,
                "dependency_material": f.dependency_material,
                "requirement_display_no": f.requirement_display_no,
            }
            for f in report_input.follow_ups
        ],
        "unprocessed_inputs": [
            {
                "message_id": u.message_id,
                "input_seq": u.input_seq,
                "processing_status": u.processing_status,
                "error_code": u.error_code,
            }
            for u in report_input.unprocessed_inputs
        ],
        "question_plan": [
            {
                "dimension_code": q.dimension_code.value,
                "dimension_label": DIMENSION_LABELS_ZH[q.dimension_code],
                "status": q.status,
                "next_question": q.next_question,
            }
            for q in report_input.question_plan
        ],
        "unresolved": unresolved,
        "collection_complete": unresolved["is_complete"],
    }
    return ReportDocument(snapshot=snapshot, sections=sections, unresolved=unresolved)


def snapshot_hash(document: ReportDocument) -> str:
    return sha256_hex(canonical_json(document.snapshot))


def content_hash(markdown: str) -> str:
    return sha256_hex(markdown)
