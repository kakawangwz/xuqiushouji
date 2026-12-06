"""Request/response DTOs for ``/api/v1`` (contracts/rest-api.md).

Response DTOs always expose the three independent requirement attributes
(``requirement_type``, ``status``, ``authority_status``) separately.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from roster_agent.domain.enums import (
    AnalysisFeedbackType,
    AuthorityStatus,
    ConfirmationMethod,
    ConflictStatus,
    ConflictType,
    ConstraintType,
    DeletionRequestStatus,
    DeletionResourceType,
    DetectorType,
    DimensionCode,
    EmergencyAccessResourceType,
    EmergencyAccessStatus,
    FollowUpStatus,
    FollowUpType,
    ImpactLevel,
    PriorityStatus,
    QuestionNodeStatus,
    QuestionPlanAction,
    ReportType,
    RequirementStatus,
    RequirementType,
    ScenarioType,
    SessionControlCommand,
    SessionStatus,
    ValueType,
)

FROZEN = ConfigDict(extra="forbid")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------
# Auth & templates
# --------------------------------------------------------------------------
class ScopeDto(BaseModel):
    scope_type: str
    scope_code: str


class MeResponse(BaseModel):
    user_id: str
    tenant_id: str
    display_name: str
    roles: list[str]
    scopes: list[ScopeDto]


class LoginRequest(BaseModel):
    model_config = FROZEN
    issuer: str = Field(default="local", max_length=200)
    subject: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class TemplateSummary(BaseModel):
    template_code: str
    version: str
    published_at: datetime | None
    dimensions: list[str]


# --------------------------------------------------------------------------
# Sessions
# --------------------------------------------------------------------------
class SessionScopeRequest(BaseModel):
    model_config = FROZEN
    org_unit_codes: list[str] = Field(default_factory=list, max_length=50)
    org_unit_labels: list[str] = Field(default_factory=list, max_length=50)
    campus_codes: list[str] = Field(default_factory=list, max_length=20)
    department_codes: list[str] = Field(default_factory=list, max_length=50)


class CreateSessionRequest(BaseModel):
    model_config = FROZEN
    title: str = Field(min_length=1, max_length=200)
    template_code: str = Field(default="hospital_roster_general", max_length=64)
    scenario_type: ScenarioType = ScenarioType.NEW_SYSTEM
    declared_business_role: str | None = Field(default=None, max_length=64)
    scope: SessionScopeRequest = Field(default_factory=SessionScopeRequest)


class SessionCreatedResponse(BaseModel):
    session_id: str
    status: SessionStatus
    template_code: str
    template_version: str
    scenario_type: ScenarioType
    revision: int
    created_at: datetime


class SessionSummary(BaseModel):
    session_id: str
    title: str
    status: SessionStatus
    scenario_type: ScenarioType
    template_code: str
    template_version: str
    revision: int
    question_plan_revision: int
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None = None
    latest_report_version: int | None = None


class SessionDetail(SessionSummary):
    created_by: str
    declared_business_role: str | None = None
    scope: dict[str, Any] = Field(default_factory=dict)
    next_input_seq: int
    next_process_input_seq: int
    processing_blocked_message_id: str | None = None
    processing_block_reason: str | None = None


class SessionListResponse(BaseModel):
    items: list[SessionSummary]
    next_cursor: str | None = None


class PatchSessionRequest(BaseModel):
    model_config = FROZEN
    title: str | None = Field(default=None, min_length=1, max_length=200)
    expected_revision: int | None = Field(default=None, ge=1)
    scenario_type: ScenarioType | None = None
    scope: SessionScopeRequest | None = None


class SessionControlRequest(BaseModel):
    model_config = FROZEN
    command: SessionControlCommand
    expected_session_revision: int | None = Field(default=None, ge=1)
    reason: str | None = Field(default=None, max_length=500)


# --------------------------------------------------------------------------
# Messages
# --------------------------------------------------------------------------
class SendMessageRequest(BaseModel):
    model_config = FROZEN
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("content must not be blank")
        return value


class MessageAcceptedResponse(BaseModel):
    message_id: str
    session_id: str
    input_seq: int
    processing_status: str
    accepted_at: datetime
    events_url: str


class MessageDto(BaseModel):
    message_id: str
    session_id: str
    sender_type: str
    input_seq: int | None
    message_order: int
    content_redacted: str
    content_status: str
    processing_status: str
    error_code: str | None = None
    accepted_at: datetime
    processed_at: datetime | None = None


class MessageListResponse(BaseModel):
    items: list[MessageDto]
    next_cursor: str | None = None


# --------------------------------------------------------------------------
# Requirements
# --------------------------------------------------------------------------
class RequirementFieldDto(BaseModel):
    field_code: str
    label_zh: str | None = None
    raw_value: Any = None
    normalized_value: Any = None
    display_value: str | None = None
    value_type: ValueType
    unit_code: str | None = None
    scope: dict[str, Any] = Field(default_factory=dict)
    constraint_type: ConstraintType
    field_status: str
    critical: bool = False


class EvidenceDto(BaseModel):
    evidence_id: str
    evidence_type: str
    source_message_id: str | None = None
    source_analysis_id: str | None = None
    source_extracted_field_id: str | None = None
    source_start_utf16: int | None = None
    source_end_utf16: int | None = None
    quote_redacted: str | None = None
    actor_user_id: str | None = None
    created_at: datetime | None = None


class RequirementVersionDto(BaseModel):
    version_no: int
    title: str
    description: str
    scope: dict[str, Any] = Field(default_factory=dict)
    constraint_type: ConstraintType
    priority: str | None = None
    priority_status: PriorityStatus
    change_type: str
    change_reason: str | None = None
    source_message_id: str | None = None
    changed_by: str | None = None
    created_at: datetime | None = None
    fields: list[RequirementFieldDto] = Field(default_factory=list)


class RequirementSummaryDto(BaseModel):
    requirement_id: str
    display_no: str
    title: str
    requirement_type: RequirementType
    status: RequirementStatus
    authority_status: AuthorityStatus
    dimension_code: DimensionCode
    constraint_type: ConstraintType
    priority: str | None = None
    priority_status: PriorityStatus | None = None
    version_no: int
    updated_at: datetime
    evidence_count: int = 0
    open_conflict_count: int = 0
    source_quote: str | None = None
    source_message_id: str | None = None


class RequirementStats(BaseModel):
    total: int = 0
    by_status: dict[str, int] = Field(default_factory=dict)
    by_authority: dict[str, int] = Field(default_factory=dict)
    by_dimension: dict[str, int] = Field(default_factory=dict)


class RequirementListResponse(BaseModel):
    items: list[RequirementSummaryDto]
    stats: RequirementStats
    next_cursor: str | None = None


class RequirementDetailDto(RequirementSummaryDto):
    description: str = ""
    scope: dict[str, Any] = Field(default_factory=dict)
    withdrawn_at: datetime | None = None
    created_at: datetime | None = None
    fields: list[RequirementFieldDto] = Field(default_factory=list)
    evidences: list[EvidenceDto] = Field(default_factory=list)
    versions: list[RequirementVersionDto] = Field(default_factory=list)
    status_history: list[dict[str, Any]] = Field(default_factory=list)
    confirmations: list[dict[str, Any]] = Field(default_factory=list)
    authority_verifications: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    follow_ups: list[dict[str, Any]] = Field(default_factory=list)


class PatchRequirementRequest(BaseModel):
    model_config = FROZEN
    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=20000)
    priority: str | None = Field(default=None, pattern=r"^(P0|P1|P2|P3)$")
    priority_status: PriorityStatus | None = None
    fields: list[PatchFieldValue] | None = Field(default=None, max_length=100)
    change_reason: str | None = Field(default=None, max_length=500)


class PatchFieldValue(BaseModel):
    model_config = FROZEN
    field_code: str = Field(min_length=1, max_length=100)
    normalized_value: Any
    value_type: ValueType
    unit_code: str | None = Field(default=None, max_length=64)
    scope: dict[str, Any] = Field(default_factory=dict)
    constraint_type: ConstraintType = ConstraintType.UNDETERMINED
    field_status: str = "RECORDED"
    ordinal: int = Field(default=0, ge=0)


class ConfirmRequirementRequest(BaseModel):
    model_config = FROZEN
    expected_version: int = Field(ge=1)
    confirmation_method: ConfirmationMethod = ConfirmationMethod.WEB_BUTTON
    confirmation_note: str | None = Field(default=None, max_length=1000)


class WithdrawRequirementRequest(BaseModel):
    model_config = FROZEN
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)


class StatusCommandRequest(BaseModel):
    model_config = FROZEN
    expected_version: int = Field(ge=1)
    target_status: RequirementStatus
    reason: str = Field(min_length=1, max_length=500)


class AuthoritySourceReference(BaseModel):
    model_config = FROZEN
    title: str = Field(min_length=1, max_length=300)
    document_no: str = Field(min_length=1, max_length=120)
    version: str = Field(min_length=1, max_length=60)
    clause: str | None = Field(default=None, max_length=120)
    url: str | None = Field(default=None, max_length=500)


class AuthorityVerificationRequest(BaseModel):
    model_config = FROZEN
    version_no: int = Field(ge=1)
    source_reference: AuthoritySourceReference
    scope: dict[str, Any] = Field(default_factory=dict)
    effective_from: date | None = None
    effective_to: date | None = None
    verification_result: Literal["SOURCE_PROVIDED", "AUTHORIZED_VERIFIED"]
    note: str | None = Field(default=None, max_length=1000)


class AuthorityVerificationDto(BaseModel):
    verification_id: str
    requirement_id: str
    version_no: int
    verifier_user_id: str
    verifier_role: str
    source_reference: dict[str, Any]
    scope: dict[str, Any]
    effective_from: date | None
    effective_to: date | None
    verification_result: AuthorityStatus
    note: str | None
    created_at: datetime


# --------------------------------------------------------------------------
# Question plan
# --------------------------------------------------------------------------
class QuestionMissingFieldDto(BaseModel):
    field_code: str
    label_zh: str


class QuestionNodeDto(BaseModel):
    question_id: str
    dimension_code: DimensionCode
    dimension_label: str
    status: QuestionNodeStatus
    priority: int
    position: int
    coverage: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[QuestionMissingFieldDto] = Field(default_factory=list)
    partial: bool = False
    follow_up_asks: int = 0


class QuestionPlanResponse(BaseModel):
    plan_revision: int
    nodes: list[QuestionNodeDto]
    next_question_id: str | None = None
    next_question_text: str | None = None


class QuestionPlanPatchRequest(BaseModel):
    model_config = FROZEN
    expected_question_plan_revision: int = Field(ge=1)
    action: QuestionPlanAction
    question_ids: list[str] = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=1, max_length=500)


# --------------------------------------------------------------------------
# Conflicts & follow-ups
# --------------------------------------------------------------------------
class ConflictParticipantDto(BaseModel):
    requirement_id: str
    display_no: str
    version_no: int
    title: str
    status_before_conflict: RequirementStatus
    evidence_id: str | None = None


class ConflictDto(BaseModel):
    conflict_id: str
    session_id: str
    conflict_type: ConflictType
    rule_code: str | None
    impact_level: ImpactLevel
    detector_type: DetectorType
    status: ConflictStatus
    description: str
    resolution_question: str | None
    resolution_summary: str | None = None
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    participants: list[ConflictParticipantDto] = Field(default_factory=list)


class ConflictListResponse(BaseModel):
    items: list[ConflictDto]


class ResolveConflictRequest(BaseModel):
    model_config = FROZEN
    resolution_summary: str = Field(min_length=1, max_length=2000)
    resulting_requirement_ids: list[str] = Field(default_factory=list, max_length=50)
    expected_versions: dict[str, int] = Field(default_factory=dict)


class FollowUpDto(BaseModel):
    follow_up_id: str
    requirement_id: str
    requirement_display_no: str | None = None
    follow_up_type: FollowUpType
    todo: str
    responsible_role: str | None = None
    owner_user_id: str | None = None
    due_date: date | None = None
    dependency_material: str | None = None
    status: FollowUpStatus
    created_at: datetime
    updated_at: datetime


class FollowUpListResponse(BaseModel):
    items: list[FollowUpDto]


class UpdateFollowUpRequest(BaseModel):
    model_config = FROZEN
    expected_status: FollowUpStatus
    status: FollowUpStatus | None = None
    responsible_role: str | None = Field(default=None, max_length=64)
    owner_user_id: str | None = None
    due_date: date | None = None
    dependency_material: str | None = Field(default=None, max_length=500)


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------
class CreateReportRequest(BaseModel):
    model_config = FROZEN
    report_type: ReportType
    requested_after_input_seq: int | None = Field(default=None, ge=0)


class ReportRequestResponse(BaseModel):
    report_request_id: str
    session_id: str
    report_type: ReportType
    status: str
    error_code: str | None = None
    requested_after_input_seq: int
    created_at: datetime


class ReportSummary(BaseModel):
    report_id: str
    session_id: str
    report_type: ReportType
    report_version: int
    snapshot_revision: int
    snapshot_hash: str
    content_hash: str
    status: str
    generated_by: str
    generated_at: datetime
    unresolved_total: int
    collection_complete: bool


class ReportDetail(ReportSummary):
    snapshot: dict[str, Any] = Field(default_factory=dict)


class ReportVersionListResponse(BaseModel):
    items: list[ReportSummary]


class ReportMarkdownResponse(BaseModel):
    report_id: str
    report_version: int
    content_md: str
    content_hash: str


# --------------------------------------------------------------------------
# Admin: controlled deletion
# --------------------------------------------------------------------------
class CreateDeletionRequest(BaseModel):
    model_config = FROZEN
    resource_type: DeletionResourceType
    resource_ids: list[str] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1000)
    legal_basis: str = Field(min_length=1, max_length=500)
    retention_policy_version: str = Field(min_length=1, max_length=32)


class DeletionRequestDto(BaseModel):
    request_id: str
    resource_type: DeletionResourceType
    status: DeletionRequestStatus
    requested_by: str
    reason: str
    legal_basis: str
    retention_policy_version: str
    approval_note: str | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    rejection_reason: str | None = None
    rejected_by: str | None = None
    rejected_at: datetime | None = None
    executed_by: str | None = None
    executed_at: datetime | None = None
    result: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class ApproveDeletionRequest(BaseModel):
    model_config = FROZEN
    expected_status: DeletionRequestStatus
    approval_note: str = Field(min_length=1, max_length=1000)


class RejectDeletionRequest(BaseModel):
    model_config = FROZEN
    expected_status: DeletionRequestStatus
    rejection_reason: str = Field(min_length=1, max_length=1000)


class ExecuteDeletionRequest(BaseModel):
    model_config = FROZEN
    expected_status: DeletionRequestStatus
    confirmation: Literal["EXECUTE"]


# --------------------------------------------------------------------------
# Admin: emergency access (T159)
# --------------------------------------------------------------------------
class CreateEmergencyAccessRequest(BaseModel):
    model_config = FROZEN
    resource_type: EmergencyAccessResourceType
    resource_id: uuid.UUID
    reason: str = Field(min_length=1, max_length=1000)


class EmergencyAccessDecisionRequest(BaseModel):
    model_config = FROZEN
    expected_status: EmergencyAccessStatus
    decision_note: str | None = Field(default=None, max_length=1000)


class ExecuteEmergencyAccessRequest(BaseModel):
    model_config = FROZEN
    expected_status: EmergencyAccessStatus = EmergencyAccessStatus.APPROVED


class EmergencyAccessDto(BaseModel):
    request_id: str
    resource_type: EmergencyAccessResourceType
    resource_id: str
    reason: str
    status: EmergencyAccessStatus
    requested_by: str
    approved_by: str | None = None
    decision_note: str | None = None
    decided_at: datetime | None = None
    granted_at: datetime | None = None
    expires_at: datetime | None = None
    executed_by: str | None = None
    executed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class EmergencyAccessExecuteResponse(BaseModel):
    request: EmergencyAccessDto
    resource: dict[str, Any]


# --------------------------------------------------------------------------
# Analysis (re-exported from analysis_dto for router convenience)
# --------------------------------------------------------------------------
class AnalysisFeedbackRequest(BaseModel):
    model_config = FROZEN
    feedback_type: AnalysisFeedbackType
    comment: str | None = Field(default=None, max_length=1000)


PatchRequirementRequest.model_rebuild()
RequirementDetailDto.model_rebuild()
