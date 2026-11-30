"""Session restore payload (FR-002, SC-008).

Restore returns exactly what the three columns need, plus a consistency report
so the UI can tell the user when something was left unprocessed.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from roster_agent.application.dto.api_models import (
    MessageDto,
    QuestionPlanResponse,
    ReportSummary,
    RequirementSummaryDto,
    SessionDetail,
)


class RestoreConsistency(BaseModel):
    message_order_contiguous: bool
    unprocessed_input_count: int
    failed_final_count: int
    open_clarification_count: int
    session_revision: int
    question_plan_revision: int
    latest_report_version: int | None = None
    consistent: bool


class SessionRestoreResponse(BaseModel):
    session: SessionDetail
    messages: list[MessageDto] = Field(default_factory=list)
    requirements: list[RequirementSummaryDto] = Field(default_factory=list)
    question_plan: QuestionPlanResponse
    latest_report: ReportSummary | None = None
    consistency: RestoreConsistency
