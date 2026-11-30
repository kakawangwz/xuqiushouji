"""Pure requirement value objects used by domain decisions and report building.

These objects carry no framework imports.  Repositories map persistence rows to
these shapes before calling domain code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from roster_agent.domain.enums import (
    AuthorityStatus,
    ConfidenceLevel,
    ConstraintType,
    DimensionCode,
    EvidenceType,
    FieldStatus,
    PriorityStatus,
    RequirementStatus,
    RequirementType,
    ValueType,
)
from roster_agent.domain.errors import EvidenceRequired


@dataclass(slots=True, frozen=True)
class FieldValue:
    field_code: str
    value: Any
    value_type: ValueType = ValueType.STRING
    unit_code: str | None = None
    scope: dict[str, Any] = field(default_factory=dict)
    constraint_type: ConstraintType = ConstraintType.UNDETERMINED
    confidence_level: ConfidenceLevel = ConfidenceLevel.MEDIUM
    field_status: FieldStatus = FieldStatus.RECORDED
    source_extracted_field_id: str | None = None


@dataclass(slots=True, frozen=True)
class EvidenceRef:
    evidence_type: EvidenceType
    source_message_id: str | None = None
    source_analysis_id: str | None = None
    source_extracted_field_id: str | None = None
    source_start_utf16: int | None = None
    source_end_utf16: int | None = None
    quote_redacted: str | None = None
    actor_user_id: str | None = None


@dataclass(slots=True)
class RequirementSnapshot:
    """The projection needed to decide transitions, conflicts and reports."""

    requirement_id: str
    display_no: str
    requirement_type: RequirementType
    dimension_code: DimensionCode
    status: RequirementStatus
    authority_status: AuthorityStatus
    current_version: int
    title: str
    description: str = ""
    scope: dict[str, Any] = field(default_factory=dict)
    priority: str | None = None
    priority_status: PriorityStatus | None = None
    constraint_type: ConstraintType = ConstraintType.UNDETERMINED
    fields: tuple[FieldValue, ...] = ()
    evidences: tuple[EvidenceRef, ...] = ()
    updated_at: datetime | None = None

    def has_locatable_evidence(self) -> bool:
        return any(
            e.evidence_type is not EvidenceType.AI_SUGGESTION
            and e.source_start_utf16 is not None
            and e.source_end_utf16 is not None
            and e.source_end_utf16 > e.source_start_utf16
            for e in self.evidences
        )

    def ensure_evidence_for_valid_field(self) -> None:
        """Every recorded (non-AI) field needs a locatable source (invariant 4)."""
        if not self.fields:
            return
        if not self.has_locatable_evidence() and not any(
            e.evidence_type is EvidenceType.USER_CONFIRMATION for e in self.evidences
        ):
            raise EvidenceRequired(
                f"Requirement {self.display_no} has fields but no locatable evidence",
                details={"requirement_id": self.requirement_id},
            )

    def field_by_code(self, field_code: str) -> tuple[FieldValue, ...]:
        return tuple(f for f in self.fields if f.field_code == field_code)


@dataclass(slots=True)
class RequirementVersionData:
    version_no: int
    title: str
    description: str
    scope: dict[str, Any]
    constraint_type: ConstraintType
    priority: str | None
    priority_status: PriorityStatus
    fields: tuple[FieldValue, ...]
    change_type: str
    change_reason: str | None = None
    source_message_id: str | None = None
    changed_by: str | None = None
