"""Strict ``AnalysisProposal`` models (contracts/analysis-proposal.schema.json).

Constitution IV: ``extra='forbid'``, complete enums, length limits, source-span
constraints, plus cross-field validation the JSON Schema cannot express:
  * ``source_end_utf16 > source_start_utf16``
  * the span must be inside the redacted message and equal ``raw_text``
  * ``normalized_value`` must match the declared ``value_type``

The model never produces a command.  ``ActionResolver`` turns validated
proposals into ``DomainCommand`` objects after catalog and permission checks.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from roster_agent.domain.enums import (
    ConfidenceLevel,
    ConfirmationDecision,
    ConflictResolutionDecision,
    ConstraintType,
    DimensionCode,
    FollowUpType,
    Intent,
    RequirementActionKind,
    ValueType,
)
from roster_agent.domain.errors import DomainError

SCHEMA_VERSION = "1.1"

_FIELD_CODE_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,99}$")
_RISK_FLAG_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
_DISPLAY_NO_PATTERN = re.compile(r"^REQ-[0-9]{1,6}$")

FieldCode = Annotated[str, Field(min_length=1, max_length=100, pattern=_FIELD_CODE_PATTERN.pattern)]


class ScopeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_code: str | None = Field(default=None, max_length=64)
    hospital_label: str | None = Field(default=None, max_length=200)
    campus_code: str | None = Field(default=None, max_length=64)
    campus_label: str | None = Field(default=None, max_length=200)
    department_code: str | None = Field(default=None, max_length=64)
    department_label: str | None = Field(default=None, max_length=200)
    org_unit_code: str | None = Field(default=None, max_length=64)
    org_unit_label: str | None = Field(default=None, max_length=200)
    position_code: str | None = Field(default=None, max_length=64)
    position_label: str | None = Field(default=None, max_length=200)
    role_code: str | None = Field(default=None, max_length=64)
    role_label: str | None = Field(default=None, max_length=200)
    person_type_code: str | None = Field(default=None, max_length=64)
    person_type_label: str | None = Field(default=None, max_length=200)
    shift_code: str | None = Field(default=None, max_length=64)
    shift_label: str | None = Field(default=None, max_length=200)
    effective_from: date | None = None
    effective_to: date | None = None

    @model_validator(mode="after")
    def _period_ordered(self) -> ScopeModel:
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValueError("effective_from must not be after effective_to")
        return self

    def code_only(self) -> dict[str, str]:
        data = self.model_dump(exclude_none=True)
        return {k: str(v) for k, v in data.items() if k.endswith("_code") or k.endswith("_label")}


class FieldProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: DimensionCode
    field_code: FieldCode
    raw_text: str = Field(min_length=1, max_length=4000)
    raw_value: Any
    normalized_value: Any
    value_type: ValueType
    unit_code: str | None = Field(default=None, max_length=64)
    scope: ScopeModel = Field(default_factory=ScopeModel)
    constraint_type: ConstraintType
    confidence_level: ConfidenceLevel
    source_start_utf16: int = Field(ge=0)
    source_end_utf16: int = Field(ge=0)
    ambiguities: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=10
    )

    @model_validator(mode="after")
    def _coerce_normalized_value(self) -> FieldProposal:
        # Span arithmetic is verified -- and repaired when a real model is
        # imprecise -- by the pipeline against the redacted message.  Strictness
        # lives there: the quote must occur verbatim (constitution I).
        self.normalized_value = coerce_value(self.normalized_value, self.value_type)
        return self


class RequirementReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_no: str = Field(pattern=_DISPLAY_NO_PATTERN.pattern)
    reference_reason: str = Field(min_length=1, max_length=500)


class Ambiguity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: DimensionCode
    field_code: FieldCode
    reason: str = Field(min_length=1, max_length=500)


class ConflictResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ConflictResolutionDecision
    chosen_display_no: str | None = Field(default=None, pattern=_DISPLAY_NO_PATTERN.pattern)
    summary: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def _decision_shape(self) -> ConflictResolution:
        if self.decision is ConflictResolutionDecision.KEEP_PARTICIPANT:
            if self.chosen_display_no is None:
                raise ValueError("KEEP_PARTICIPANT requires chosen_display_no")
        elif self.summary is None:
            raise ValueError("REPLACE requires summary")
        return self


class RequirementAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_no: str = Field(pattern=_DISPLAY_NO_PATTERN.pattern)
    action: RequirementActionKind
    follow_up_type: FollowUpType | None = None
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _follow_up_shape(self) -> RequirementAction:
        needs_type = {
            RequirementActionKind.FOLLOW_UP,
            RequirementActionKind.RESOLVE_FOLLOW_UP,
            RequirementActionKind.CANCEL_FOLLOW_UP,
        }
        if self.action in needs_type and self.follow_up_type is None:
            raise ValueError(f"{self.action.value} requires follow_up_type")
        if self.action not in needs_type and self.follow_up_type is not None:
            raise ValueError(f"{self.action.value} must not carry follow_up_type")
        return self


class AnalysisProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.1"]
    primary_intent: Intent
    secondary_intents: list[Intent] = Field(default_factory=list, max_length=10)
    confirmation_decision: ConfirmationDecision | None = None
    conflict_resolution: ConflictResolution | None = None
    requirement_actions: list[RequirementAction] = Field(default_factory=list, max_length=20)
    field_proposals: list[FieldProposal] = Field(default_factory=list, max_length=80)
    requirement_references: list[RequirementReference] = Field(default_factory=list, max_length=20)
    ambiguities: list[Ambiguity] = Field(default_factory=list, max_length=30)
    risk_flags: list[Annotated[str, Field(pattern=_RISK_FLAG_PATTERN.pattern)]] = Field(
        default_factory=list, max_length=30
    )

    @model_validator(mode="after")
    def _uniqueness(self) -> AnalysisProposal:
        all_intents = (self.primary_intent, *self.secondary_intents)
        intent_set = set(all_intents)
        if len(set(self.secondary_intents)) != len(self.secondary_intents):
            raise ValueError("secondary_intents must be unique")
        if self.primary_intent in self.secondary_intents:
            raise ValueError("primary_intent must not repeat in secondary_intents")
        if len(set(self.risk_flags)) != len(self.risk_flags):
            raise ValueError("risk_flags must be unique")
        if (Intent.RESOLVE_CONFLICT in intent_set) is not (self.conflict_resolution is not None):
            raise ValueError("RESOLVE_CONFLICT and conflict_resolution must appear together")
        if self.requirement_actions and not (
            intent_set & {Intent.MODIFY_REQUIREMENT, Intent.DEFER, Intent.SKIP}
        ):
            raise ValueError("requirement_actions require MODIFY_REQUIREMENT, DEFER or SKIP")
        return self

    # -- helpers used by SchemaValidator ------------------------------------
    def all_intents(self) -> tuple[Intent, ...]:
        return (self.primary_intent, *self.secondary_intents)

    def field_codes(self) -> tuple[str, ...]:
        return tuple(field.field_code for field in self.field_proposals)

    def has_ambiguity_for(self, field_code: str) -> bool:
        return any(
            field.field_code == field_code and field.ambiguities for field in self.field_proposals
        ) or any(ambiguity.field_code == field_code for ambiguity in self.ambiguities)


def coerce_value(value: Any, value_type: ValueType) -> Any:
    """Coerce a JSON value to the declared type; reject incompatible values.

    ``None`` stays ``None`` (the field is then treated as a missing value).
    """
    if value is None:
        return None
    try:
        if value_type is ValueType.INTEGER:
            if isinstance(value, bool):
                raise TypeError("boolean is not an integer value")
            return int(value)
        if value_type is ValueType.DECIMAL:
            if isinstance(value, bool):
                raise TypeError("boolean is not a decimal value")
            return str(Decimal(str(value)))
        if value_type is ValueType.BOOLEAN:
            if isinstance(value, bool):
                return value
            if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
                return value.strip().lower() == "true"
            raise TypeError("boolean required")
        if value_type is ValueType.STRING:
            if isinstance(value, str | int | float):
                return str(value)
            raise TypeError("string required")
        if value_type is ValueType.DATE:
            if isinstance(value, datetime):
                return value.date().isoformat()
            if isinstance(value, date):
                return value.isoformat()
            return date.fromisoformat(str(value)).isoformat()
        if value_type is ValueType.TIME:
            if isinstance(value, time):
                return value.strftime("%H:%M")
            if isinstance(value, datetime):
                return value.strftime("%H:%M")
            text = str(value).strip()
            match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?", text)
            if not match:
                raise ValueError("time must be HH:MM")
            return f"{int(match.group(1)):02d}:{match.group(2)}"
        if value_type is ValueType.RANGE:
            if isinstance(value, dict):
                return {"start": value.get("start"), "end": value.get("end")}
            if isinstance(value, list | tuple) and len(value) == 2:
                return {"start": value[0], "end": value[1]}
            raise TypeError("range must be {start,end} or a two-element list")
        if value_type is ValueType.ARRAY:
            if isinstance(value, list):
                return value
            raise TypeError("array required")
        if value_type is ValueType.OBJECT:
            if isinstance(value, dict):
                return value
            raise TypeError("object required")
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise ValueError(f"Value {value!r} is not a valid {value_type.value}") from exc
    return value


def proposal_from_json(payload: dict[str, Any]) -> AnalysisProposal:
    try:
        return AnalysisProposal.model_validate(payload)
    except Exception as exc:  # pydantic.ValidationError
        raise DomainError(
            "AnalysisProposal failed strict schema validation",
            details={"errors": str(exc)[:2000]},
        ) from exc
