"""Read-only DTOs for the right-hand intent inspection panel."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class IntentFieldDto(BaseModel):
    extracted_field_id: str
    dimension_code: str
    dimension_label: str
    field_code: str
    label_zh: str | None = None
    raw_text: str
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


class IntentAmbiguityDto(BaseModel):
    dimension_code: str
    field_code: str
    reason: str


class IntentAnalysisAttemptDto(BaseModel):
    analysis_id: str
    message_id: str
    attempt_no: int
    analysis_status: str
    schema_version: str
    primary_intent: str | None = None
    secondary_intents: list[str] = Field(default_factory=list)
    dimensions: list[str] = Field(default_factory=list)
    fields: list[IntentFieldDto] = Field(default_factory=list)
    ambiguities: list[IntentAmbiguityDto] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    model_provider: str
    model_name: str
    prompt_version: str
    created_at: datetime


class IntentAnalysisResponse(BaseModel):
    message_id: str
    current: IntentAnalysisAttemptDto | None = None
    history: list[IntentAnalysisAttemptDto] = Field(default_factory=list)
