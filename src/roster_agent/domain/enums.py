"""Canonical enumerations (data-model.md §4).

Every value below is a frozen baseline.  Database CHECK constraints, Pydantic
DTOs and the frozen evaluation sets all reference this module.  Extending an
enum requires an Alembic migration plus a spec change -- never a runtime edit.
"""

from __future__ import annotations

from enum import StrEnum


class RequirementType(StrEnum):
    """WHAT the item is.  Never merged with status or authority status."""

    PAIN_POINT = "PAIN_POINT"
    GOAL = "GOAL"
    FUNCTIONAL = "FUNCTIONAL"
    BUSINESS_RULE = "BUSINESS_RULE"
    WORKFLOW = "WORKFLOW"
    CONSTRAINT = "CONSTRAINT"
    DATA = "DATA"
    PERMISSION = "PERMISSION"
    INTEGRATION = "INTEGRATION"
    REPORT = "REPORT"
    NFR = "NFR"
    ASSUMPTION = "ASSUMPTION"


class RequirementStatus(StrEnum):
    """WHERE the item is in the handling workflow."""

    RECORDED = "RECORDED"
    TO_CLARIFY = "TO_CLARIFY"
    TO_CONFIRM = "TO_CONFIRM"
    CONFIRMED = "CONFIRMED"
    FOLLOW_UP = "FOLLOW_UP"
    CONFLICT = "CONFLICT"
    DEFERRED = "DEFERRED"
    SKIPPED = "SKIPPED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    WITHDRAWN = "WITHDRAWN"


class AuthorityStatus(StrEnum):
    """WHETHER the item passed formal policy verification. Independent of status."""

    NOT_REQUIRED = "NOT_REQUIRED"
    TO_VERIFY = "TO_VERIFY"
    SOURCE_PROVIDED = "SOURCE_PROVIDED"
    AUTHORIZED_VERIFIED = "AUTHORIZED_VERIFIED"


class SessionStatus(StrEnum):
    INIT = "INIT"
    COLLECTING = "COLLECTING"
    LISTENING = "LISTENING"
    CLARIFYING = "CLARIFYING"
    REVIEWING = "REVIEWING"
    REPORT_READY = "REPORT_READY"
    PAUSED = "PAUSED"
    CLOSED = "CLOSED"


class ScenarioType(StrEnum):
    NEW_SYSTEM = "NEW_SYSTEM"
    REPLACE_LEGACY = "REPLACE_LEGACY"
    LOCAL_OPTIMIZATION = "LOCAL_OPTIMIZATION"


class MessageProcessingStatus(StrEnum):
    RECEIVED = "RECEIVED"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    RETRY_WAIT = "RETRY_WAIT"
    COMPLETED = "COMPLETED"
    FAILED_FINAL = "FAILED_FINAL"
    SKIPPED_PROCESSING = "SKIPPED_PROCESSING"


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    RETRY_WAIT = "RETRY_WAIT"
    SUCCEEDED = "SUCCEEDED"
    FAILED_FINAL = "FAILED_FINAL"
    CANCELLED = "CANCELLED"


class QuestionNodeStatus(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    READY = "READY"
    ASKED = "ASKED"
    ENOUGH_INFO = "ENOUGH_INFO"
    DEFERRED = "DEFERRED"
    SKIPPED = "SKIPPED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    BLOCKED = "BLOCKED"


class SenderType(StrEnum):
    USER = "USER"
    ASSISTANT = "ASSISTANT"
    SYSTEM = "SYSTEM"


class ContentStatus(StrEnum):
    SAFE = "SAFE"
    REDACTED = "REDACTED"


class AnalysisStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


class ConstraintType(StrEnum):
    HARD = "HARD"
    SOFT = "SOFT"
    UNDETERMINED = "UNDETERMINED"


class ConfidenceLevel(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ValueType(StrEnum):
    STRING = "STRING"
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    BOOLEAN = "BOOLEAN"
    DATE = "DATE"
    TIME = "TIME"
    RANGE = "RANGE"
    OBJECT = "OBJECT"
    ARRAY = "ARRAY"


class FieldStatus(StrEnum):
    RECORDED = "RECORDED"
    TO_CONFIRM = "TO_CONFIRM"
    TO_CLARIFY = "TO_CLARIFY"
    FOLLOW_UP = "FOLLOW_UP"


class EvidenceType(StrEnum):
    USER_MESSAGE = "USER_MESSAGE"
    USER_CONFIRMATION = "USER_CONFIRMATION"
    AUTHORIZED_DOCUMENT = "AUTHORIZED_DOCUMENT"
    AUTHORIZED_SYSTEM = "AUTHORIZED_SYSTEM"
    AI_SUGGESTION = "AI_SUGGESTION"


class ConfirmationMethod(StrEnum):
    WEB_BUTTON = "WEB_BUTTON"
    EXPLICIT_TEXT = "EXPLICIT_TEXT"
    REVIEW_WORKFLOW = "REVIEW_WORKFLOW"
    #: User directly stated a PAIN_POINT/GOAL; no separate click was required.
    USER_STATEMENT = "USER_STATEMENT"


class PriorityStatus(StrEnum):
    AI_SUGGESTED = "AI_SUGGESTED"
    USER_CONFIRMED = "USER_CONFIRMED"
    PROJECT_LEAD_CONFIRMED = "PROJECT_LEAD_CONFIRMED"


class ReportType(StrEnum):
    STAGE = "STAGE"
    FINAL = "FINAL"
    CHANGE = "CHANGE"


class ReportRequestStatus(StrEnum):
    QUEUED = "QUEUED"
    WAITING_BARRIER = "WAITING_BARRIER"
    GENERATING = "GENERATING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class FollowUpType(StrEnum):
    AUTHORITY_SOURCE = "AUTHORITY_SOURCE"
    EXTERNAL_CONFIRMATION = "EXTERNAL_CONFIRMATION"
    DATA_MISSING = "DATA_MISSING"
    SCOPE_CONFIRMATION = "SCOPE_CONFIRMATION"


class FollowUpStatus(StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
    CANCELLED = "CANCELLED"


class AuditResultStatus(StrEnum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    DENIED = "DENIED"


class DeletionRequestStatus(StrEnum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTING = "EXECUTING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class DeletionResourceType(StrEnum):
    MESSAGE_CONTENT = "MESSAGE_CONTENT"
    REPORT_CONTENT = "REPORT_CONTENT"
    SESSION_CONTENT = "SESSION_CONTENT"


class EmergencyAccessStatus(StrEnum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class EmergencyAccessResourceType(StrEnum):
    SESSION = "SESSION"
    REQUIREMENT = "REQUIREMENT"
    REPORT = "REPORT"


class ReportSnapshotStatus(StrEnum):
    READY = "READY"
    REVOKED = "REVOKED"


class ActorType(StrEnum):
    USER = "USER"
    AGENT = "AGENT"
    SYSTEM = "SYSTEM"


class RoleCode(StrEnum):
    BUSINESS_USER = "BUSINESS_USER"
    UNIT_MANAGER = "UNIT_MANAGER"
    POLICY_VERIFIER = "POLICY_VERIFIER"
    PROJECT_EDITOR = "PROJECT_EDITOR"
    TENANT_ADMIN = "TENANT_ADMIN"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


class ConflictType(StrEnum):
    VALUE_CONFLICT = "VALUE_CONFLICT"
    TIMING_CONFLICT = "TIMING_CONFLICT"
    ROLE_CONFLICT = "ROLE_CONFLICT"
    SEVERITY_CONFLICT = "SEVERITY_CONFLICT"
    SEMANTIC_CONFLICT = "SEMANTIC_CONFLICT"


class ImpactLevel(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class DetectorType(StrEnum):
    DETERMINISTIC = "DETERMINISTIC"
    SEMANTIC = "SEMANTIC"


class ConflictStatus(StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


class DimensionCode(StrEnum):
    """The frozen 17-dimension baseline (data-model.md §4)."""

    GOAL_SCOPE = "GOAL_SCOPE"
    ROLES_DECISION = "ROLES_DECISION"
    ORG_UNITS = "ORG_UNITS"
    CURRENT_PROCESS_PAIN_POINTS = "CURRENT_PROCESS_PAIN_POINTS"
    STAFF_QUALIFICATIONS = "STAFF_QUALIFICATIONS"
    SCHEDULE_CYCLE_SHIFTS = "SCHEDULE_CYCLE_SHIFTS"
    STAFFING_COVERAGE = "STAFFING_COVERAGE"
    HARD_CONSTRAINTS = "HARD_CONSTRAINTS"
    SOFT_PREFERENCES_FAIRNESS = "SOFT_PREFERENCES_FAIRNESS"
    AVAILABILITY_LEAVE = "AVAILABILITY_LEAVE"
    SCHEDULING_WORKFLOW = "SCHEDULING_WORKFLOW"
    EXCEPTIONS_CHANGES = "EXCEPTIONS_CHANGES"
    PERMISSIONS_AUDIT_NOTIFICATIONS = "PERMISSIONS_AUDIT_NOTIFICATIONS"
    DATA_INTEGRATIONS = "DATA_INTEGRATIONS"
    REPORTS_METRICS = "REPORTS_METRICS"
    NON_FUNCTIONAL_ROLLOUT = "NON_FUNCTIONAL_ROLLOUT"
    PRIORITY_ACCEPTANCE = "PRIORITY_ACCEPTANCE"


DIMENSION_ORDER: tuple[DimensionCode, ...] = tuple(DimensionCode)

DIMENSION_LABELS_ZH: dict[DimensionCode, str] = {
    DimensionCode.GOAL_SCOPE: "目标与范围",
    DimensionCode.ROLES_DECISION: "用户角色与决策关系",
    DimensionCode.ORG_UNITS: "组织与排班单元",
    DimensionCode.CURRENT_PROCESS_PAIN_POINTS: "现状流程与痛点",
    DimensionCode.STAFF_QUALIFICATIONS: "人员与资质",
    DimensionCode.SCHEDULE_CYCLE_SHIFTS: "排班周期与班次",
    DimensionCode.STAFFING_COVERAGE: "人员配置/覆盖需求",
    DimensionCode.HARD_CONSTRAINTS: "硬性约束",
    DimensionCode.SOFT_PREFERENCES_FAIRNESS: "软性偏好与公平性",
    DimensionCode.AVAILABILITY_LEAVE: "可用性与请休假",
    DimensionCode.SCHEDULING_WORKFLOW: "排班工作流",
    DimensionCode.EXCEPTIONS_CHANGES: "异常与变更",
    DimensionCode.PERMISSIONS_AUDIT_NOTIFICATIONS: "权限、审计与通知",
    DimensionCode.DATA_INTEGRATIONS: "数据与系统集成",
    DimensionCode.REPORTS_METRICS: "报表与指标",
    DimensionCode.NON_FUNCTIONAL_ROLLOUT: "非功能与上线",
    DimensionCode.PRIORITY_ACCEPTANCE: "优先级与验收",
}


class Intent(StrEnum):
    """Canonical intent names (schema + code).  Aliases are NOT accepted.

    The 14 ``ROUTE_INTENTS`` are the only values a new model proposal may use.
    Deprecated values remain readable for historical analyses; they are rejected
    by ``AnalysisProposal`` and normalized for display/routing.
    """

    ANSWER = "ANSWER"
    ASK_CLARIFICATION = "ASK_CLARIFICATION"
    ADD_REQUIREMENT = "ADD_REQUIREMENT"
    MODIFY_REQUIREMENT = "MODIFY_REQUIREMENT"
    WITHDRAW_REQUIREMENT = "WITHDRAW_REQUIREMENT"
    SKIP = "SKIP"
    DEFER = "DEFER"
    REORDER = "REORDER"
    PAUSE_LISTEN = "PAUSE_LISTEN"
    LISTEN = "LISTEN"
    RESUME = "RESUME"
    REPORT = "REPORT"
    CLOSE_SESSION = "CLOSE_SESSION"
    OFF_TOPIC = "OFF_TOPIC"
    SENSITIVE_PRIVACY = "SENSITIVE_PRIVACY"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    PRODUCT_HELP = "PRODUCT_HELP"
    ASK_QUESTION = "ASK_QUESTION"
    CONFIRM_REQUIREMENT = "CONFIRM_REQUIREMENT"


#: The 14 route intents a new analysis proposal may emit.
ROUTE_INTENTS: frozenset[Intent] = frozenset(
    {
        Intent.ADD_REQUIREMENT,
        Intent.MODIFY_REQUIREMENT,
        Intent.WITHDRAW_REQUIREMENT,
        Intent.CONFIRM_REQUIREMENT,
        Intent.DEFER,
        Intent.SKIP,
        Intent.LISTEN,
        Intent.RESUME,
        Intent.REPORT,
        Intent.CLOSE_SESSION,
        Intent.ASK_QUESTION,
        Intent.OFF_TOPIC,
        Intent.OUT_OF_SCOPE,
        Intent.SENSITIVE_PRIVACY,
    }
)

#: Legacy values kept for reading historical analyses only.
DEPRECATED_INTENTS: frozenset[Intent] = frozenset(
    {
        Intent.ANSWER,
        Intent.ASK_CLARIFICATION,
        Intent.PRODUCT_HELP,
        Intent.PAUSE_LISTEN,
        Intent.REORDER,
    }
)


def normalize_intent(intent: Intent) -> Intent:
    """Map a legacy intent to its closest route intent for display/routing.

    ``REORDER`` has no chat route and is returned unchanged; callers that route
    it should treat it as a no-op.  New proposals never contain legacy values.
    """
    return {
        Intent.ANSWER: Intent.ADD_REQUIREMENT,
        Intent.ASK_CLARIFICATION: Intent.ASK_QUESTION,
        Intent.PRODUCT_HELP: Intent.ASK_QUESTION,
        Intent.PAUSE_LISTEN: Intent.LISTEN,
    }.get(intent, intent)


class ConfirmationDecision(StrEnum):
    """Explicit answer to a pending confirmation/withdrawal question."""

    CONFIRM = "CONFIRM"
    REJECT = "REJECT"
    UNCLEAR = "UNCLEAR"


class SessionControlCommand(StrEnum):
    LISTEN = "LISTEN"
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    REVIEW = "REVIEW"
    CLOSE = "CLOSE"


class QuestionPlanAction(StrEnum):
    SKIP = "SKIP"
    DEFER = "DEFER"
    REORDER = "REORDER"
    REOPEN = "REOPEN"


class AnalysisFeedbackType(StrEnum):
    MARKED_CORRECT = "MARKED_CORRECT"
    IGNORED = "IGNORED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class MembershipStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    REMOVED = "REMOVED"


class TenantStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


class ScopeType(StrEnum):
    CAMPUS = "CAMPUS"
    DEPARTMENT = "DEPARTMENT"
    ORG_UNIT = "ORG_UNIT"


class ChangeType(StrEnum):
    CREATED = "CREATED"
    UPDATED = "UPDATED"
    CORRECTED = "CORRECTED"
    CONFLICT_RESOLVED = "CONFLICT_RESOLVED"


class ReasonCode(StrEnum):
    """Reason codes persisted in ``requirement_status_history.reason_code``."""

    INITIAL_RECORD = "INITIAL_RECORD"
    FIELDS_INCOMPLETE = "FIELDS_INCOMPLETE"
    NEEDS_USER_CONFIRMATION = "NEEDS_USER_CONFIRMATION"
    USER_CONFIRMED = "USER_CONFIRMED"
    USER_DEFERRED = "USER_DEFERRED"
    USER_SKIPPED = "USER_SKIPPED"
    USER_NOT_APPLICABLE = "USER_NOT_APPLICABLE"
    USER_WITHDREW = "USER_WITHDREW"
    FOLLOW_UP_REQUIRED = "FOLLOW_UP_REQUIRED"
    CONFLICT_DETECTED = "CONFLICT_DETECTED"
    CONFLICT_RESOLVED = "CONFLICT_RESOLVED"
    CLARIFICATION_ANSWERED = "CLARIFICATION_ANSWERED"
    REOPENED = "REOPENED"
    REORDERED = "REORDERED"
    SUPERSEDED = "SUPERSEDED"
    USER_STATED = "USER_STATED"
    USER_REJECTED_CHANGE = "USER_REJECTED_CHANGE"
