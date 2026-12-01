"""SQLAlchemy models.  Importing this package registers every table on ``Base``."""

from roster_agent.infrastructure.db.models.analysis import (
    AnalysisCorrection,
    AnalysisFeedback,
    ExtractedField,
    MessageAnalysis,
)
from roster_agent.infrastructure.db.models.audit import AuditEvent, DeletionRequest
from roster_agent.infrastructure.db.models.conflict import Conflict, ConflictRequirement
from roster_agent.infrastructure.db.models.emergency import EmergencyAccessRequest
from roster_agent.infrastructure.db.models.evidence import Evidence, FollowUp
from roster_agent.infrastructure.db.models.job import (
    LlmCall,
    OutboxEvent,
    ProcessingJob,
    SessionEvent,
    SessionProcessingLease,
)
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.models.question_plan import (
    QuestionTemplateVersion,
    SessionQuestionNode,
)
from roster_agent.infrastructure.db.models.report import ReportRequest, ReportSnapshot
from roster_agent.infrastructure.db.models.requirement import (
    AuthorityVerification,
    Requirement,
    RequirementConfirmation,
    RequirementFieldValue,
    RequirementStatusHistory,
    RequirementVersion,
)
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.models.tenant import (
    MembershipRoleAssignment,
    MembershipScope,
    RoleDefinition,
    Tenant,
    TenantMembership,
    User,
)

__all__ = [
    "AnalysisCorrection",
    "AnalysisFeedback",
    "AuditEvent",
    "AuthorityVerification",
    "Conflict",
    "ConflictRequirement",
    "DeletionRequest",
    "EmergencyAccessRequest",
    "Evidence",
    "ExtractedField",
    "FollowUp",
    "LlmCall",
    "MembershipRoleAssignment",
    "MembershipScope",
    "Message",
    "MessageAnalysis",
    "OutboxEvent",
    "ProcessingJob",
    "QuestionTemplateVersion",
    "ReportRequest",
    "ReportSnapshot",
    "Requirement",
    "RequirementConfirmation",
    "RequirementFieldValue",
    "RequirementStatusHistory",
    "RequirementVersion",
    "RoleDefinition",
    "Session",
    "SessionEvent",
    "SessionProcessingLease",
    "SessionQuestionNode",
    "Tenant",
    "TenantMembership",
    "User",
]
