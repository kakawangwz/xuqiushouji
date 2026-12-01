"""Right-hand "this turn's understanding" panel DTO (FR-009).

The panel shows the *current* analysis attempt plus history.  Corrections are
returned alongside the untouched original proposal so the UI can show both.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AnalysisFieldDto(BaseModel):
    extracted_field_id: str
    dimension_code: str
    dimension_label: str
    field_code: str
    label_zh: str | None = None
    raw_text: str
    raw_value: Any = None
    normalized_value: Any = None
    display_value: str | None = None
    value_type: str
    unit_code: str | None = None
    scope: dict[str, Any] = Field(default_factory=dict)
    constraint_type: str
    confidence_level: str
    field_status: str
    source_start_utf16: int
    source_end_utf16: int
    critical: bool = False
    ambiguities: list[str] = Field(default_factory=list)


class AnalysisAmbiguityDto(BaseModel):
    dimension_code: str
    field_code: str
    reason: str


class AnalysisCorrectionDto(BaseModel):
    correction_id: str
    extracted_field_id: str
    old_value: Any = None
    new_value: Any = None
    reason: str | None = None
    actor_user_id: str
    created_at: datetime


class AnalysisAttemptDto(BaseModel):
    analysis_id: str
    message_id: str
    attempt_no: int
    analysis_status: str
    schema_version: str
    primary_intent: str | None = None
    secondary_intents: list[str] = Field(default_factory=list)
    operation_types: list[str] = Field(default_factory=list)
    related_requirement_display_nos: list[str] = Field(default_factory=list)
    dimensions: list[str] = Field(default_factory=list)
    fields: list[AnalysisFieldDto] = Field(default_factory=list)
    ambiguities: list[AnalysisAmbiguityDto] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    next_action: str | None = None
    model_provider: str
    model_name: str
    prompt_version: str
    base_session_revision: int
    created_at: datetime
    corrections: list[AnalysisCorrectionDto] = Field(default_factory=list)


class AnalysisResponse(BaseModel):
    message_id: str
    current: AnalysisAttemptDto | None = None
    history: list[AnalysisAttemptDto] = Field(default_factory=list)


class CorrectionRequest(BaseModel):
    model_config = {"extra": "forbid"}

    extracted_field_id: str
    new_value: Any
    new_unit_code: str | None = Field(default=None, max_length=64)
    new_scope: dict[str, Any] = Field(default_factory=dict)
    reason: str | None = Field(default=None, max_length=500)
    apply_to_requirement_id: str | None = None
    expected_requirement_version: int | None = Field(default=None, ge=1)


class CorrectionResponse(BaseModel):
    correction_id: str
    analysis_id: str
    extracted_field_id: str
    applied_requirement_id: str | None = None
    applied_version_no: int | None = None
