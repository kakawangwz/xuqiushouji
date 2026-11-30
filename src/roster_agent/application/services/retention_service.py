"""Controlled deletion workflow (FR-042).

State machine: PENDING_APPROVAL -> APPROVED | REJECTED; APPROVED -> EXECUTING ->
SUCCEEDED | FAILED.  Evidence, confirmations, audit events and withdrawn
requirements are never physically deleted; only content fields are cleared.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from roster_agent.application.dto.api_models import (
    ApproveDeletionRequest,
    CreateDeletionRequest,
    DeletionRequestDto,
    ExecuteDeletionRequest,
    RejectDeletionRequest,
)
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.event_service import EventService
from roster_agent.domain.enums import (
    AuditResultStatus,
    DeletionRequestStatus,
    DeletionResourceType,
    RoleCode,
)
from roster_agent.domain.errors import DomainError, ResourceNotFound, VersionConflict
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.audit import DeletionRequest
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.models.report import ReportSnapshot
from roster_agent.infrastructure.db.repositories.audit_repository import (
    DeletionRequestRepository,
)

_DELETED_MESSAGE = "[内容已按受控删除流程清除]"
_DELETED_REPORT = "[报告内容已按受控删除流程清除]"

_ALLOWED_TRANSITIONS: dict[DeletionRequestStatus, frozenset[DeletionRequestStatus]] = {
    DeletionRequestStatus.PENDING_APPROVAL: frozenset(
        {DeletionRequestStatus.APPROVED, DeletionRequestStatus.REJECTED}
    ),
    DeletionRequestStatus.APPROVED: frozenset({DeletionRequestStatus.EXECUTING}),
    DeletionRequestStatus.EXECUTING: frozenset(
        {DeletionRequestStatus.SUCCEEDED, DeletionRequestStatus.FAILED}
    ),
    DeletionRequestStatus.REJECTED: frozenset(),
    DeletionRequestStatus.SUCCEEDED: frozenset(),
    DeletionRequestStatus.FAILED: frozenset(),
}


class RetentionService:
    def __init__(
        self,
        *,
        deletions: DeletionRequestRepository,
        events: EventService,
        audit: AuditService,
        authz: AuthorizationService,
    ) -> None:
        self.deletions = deletions
        self.events = events
        self.audit = audit
        self.authz = authz

    # -- request -------------------------------------------------------------
    def create(
        self,
        principal: Principal,
        request: CreateDeletionRequest,
        *,
        idempotency_key: str,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> DeletionRequestDto:
        self.authz.ensure_can_request_deletion(principal)
        existing = self.deletions.by_idempotency(principal.tenant_id, principal.user_id, idempotency_key)
        if existing is not None:
            return self._dto(existing)
        row = DeletionRequest(
            tenant_id=principal.tenant_id,
            requested_by=principal.user_id,
            resource_type=request.resource_type.value,
            resource_ids_json=request.resource_ids,
            reason=request.reason,
            legal_basis=request.legal_basis,
            retention_policy_version=request.retention_policy_version,
            status=DeletionRequestStatus.PENDING_APPROVAL.value,
            idempotency_key=idempotency_key,
        )
        self.deletions.add(row)
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="deletion.requested",
            resource_type="DELETION_REQUEST",
            resource_id=row.id,
            source_ip=source_ip,
            request_id=request_id,
            after={
                "resource_type": row.resource_type,
                "resource_count": len(request.resource_ids),
                "retention_policy_version": row.retention_policy_version,
            },
        )
        return self._dto(row)

    def get(self, principal: Principal, request_id: uuid.UUID) -> DeletionRequestDto:
        row = self.deletions.get(principal.tenant_id, request_id)
        if row is None:
            raise ResourceNotFound("Deletion request not found")
        if not (
            principal.user_id == row.requested_by
            or principal.is_platform_admin
            or principal.has_role(RoleCode.TENANT_ADMIN)
        ):
            raise ResourceNotFound("Deletion request not found")
        return self._dto(row)

    # -- transitions ---------------------------------------------------------
    def approve(
        self,
        principal: Principal,
        request_id: uuid.UUID,
        request: ApproveDeletionRequest,
        *,
        source_ip: str | None = None,
    ) -> DeletionRequestDto:
        row = self._locked(principal, request_id)
        self.authz.ensure_can_decide_deletion(principal, str(row.requested_by))
        if row.status != request.expected_status.value:
            raise VersionConflict(
                "Deletion request status changed",
                details={"expected": request.expected_status.value, "actual": row.status},
            )
        self._ensure_transition(DeletionRequestStatus(row.status), DeletionRequestStatus.APPROVED)
        row.status = DeletionRequestStatus.APPROVED.value
        row.approved_by = principal.user_id
        row.approved_at = datetime.now(UTC)
        row.approval_note = request.approval_note
        self.deletions.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="deletion.approved",
            resource_type="DELETION_REQUEST",
            resource_id=row.id,
            source_ip=source_ip,
            after={"approval_note": request.approval_note},
        )
        return self._dto(row)

    def reject(
        self,
        principal: Principal,
        request_id: uuid.UUID,
        request: RejectDeletionRequest,
        *,
        source_ip: str | None = None,
    ) -> DeletionRequestDto:
        row = self._locked(principal, request_id)
        self.authz.ensure_can_decide_deletion(principal, str(row.requested_by))
        if row.status != request.expected_status.value:
            raise VersionConflict(
                "Deletion request status changed",
                details={"expected": request.expected_status.value, "actual": row.status},
            )
        self._ensure_transition(DeletionRequestStatus(row.status), DeletionRequestStatus.REJECTED)
        row.status = DeletionRequestStatus.REJECTED.value
        row.rejection_reason = request.rejection_reason
        row.rejected_by = principal.user_id
        row.rejected_at = datetime.now(UTC)
        self.deletions.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="deletion.rejected",
            resource_type="DELETION_REQUEST",
            resource_id=row.id,
            source_ip=source_ip,
            after={"rejection_reason": request.rejection_reason},
        )
        return self._dto(row)

    def execute(
        self,
        principal: Principal,
        request_id: uuid.UUID,
        request: ExecuteDeletionRequest,
        *,
        source_ip: str | None = None,
    ) -> DeletionRequestDto:
        row = self._locked(principal, request_id)
        self.authz.ensure_can_decide_deletion(principal, str(row.requested_by))
        if request.confirmation != "EXECUTE":
            raise DomainError("Execution requires confirmation='EXECUTE'")
        if row.status != request.expected_status.value:
            raise VersionConflict(
                "Deletion request status changed",
                details={"expected": request.expected_status.value, "actual": row.status},
            )
        self._ensure_transition(DeletionRequestStatus(row.status), DeletionRequestStatus.EXECUTING)
        row.status = DeletionRequestStatus.EXECUTING.value
        row.executed_by = principal.user_id
        row.executed_at = datetime.now(UTC)
        self.deletions.session.flush()
        try:
            counts = self._perform(row)
            row.status = DeletionRequestStatus.SUCCEEDED.value
            row.result_json = counts
            outcome = AuditResultStatus.SUCCESS
        except Exception as exc:
            row.status = DeletionRequestStatus.FAILED.value
            row.result_json = {"error": type(exc).__name__}
            outcome = AuditResultStatus.FAILURE
        self.deletions.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="deletion.executed",
            resource_type="DELETION_REQUEST",
            resource_id=row.id,
            source_ip=source_ip,
            result_status=outcome,
            after={"status": row.status, "result": row.result_json},
        )
        return self._dto(row)

    def _perform(self, row: DeletionRequest) -> dict[str, int]:
        resource_ids = [uuid.UUID(str(item)) for item in row.resource_ids_json]
        counts = {"messages": 0, "reports": 0, "sessions": 0}
        resource_type = DeletionResourceType(row.resource_type)
        if resource_type is DeletionResourceType.MESSAGE_CONTENT:
            for message_id in resource_ids:
                message = self.deletions.session.get(Message, message_id)
                if message is None or message.tenant_id != row.tenant_id:
                    continue
                message.content_redacted = _DELETED_MESSAGE
                message.content_status = "REDACTED"
                counts["messages"] += 1
        elif resource_type is DeletionResourceType.REPORT_CONTENT:
            for report_id in resource_ids:
                snapshot = self.deletions.session.get(ReportSnapshot, report_id)
                if snapshot is None or snapshot.tenant_id != row.tenant_id:
                    continue
                snapshot.content_md = _DELETED_REPORT
                snapshot.status = "REVOKED"
                counts["reports"] += 1
        else:  # SESSION_CONTENT: messages and reports only, never the ledger.
            for session_id in resource_ids:
                messages = self.deletions.session.query(Message).filter(
                    Message.tenant_id == row.tenant_id, Message.session_id == session_id
                )
                for message in messages:
                    message.content_redacted = _DELETED_MESSAGE
                    message.content_status = "REDACTED"
                    counts["messages"] += 1
                snapshots = self.deletions.session.query(ReportSnapshot).filter(
                    ReportSnapshot.tenant_id == row.tenant_id,
                    ReportSnapshot.session_id == session_id,
                )
                for snapshot in snapshots:
                    snapshot.content_md = _DELETED_REPORT
                    snapshot.status = "REVOKED"
                    counts["reports"] += 1
                counts["sessions"] += 1
        return counts

    # -- helpers -------------------------------------------------------------
    def _locked(self, principal: Principal, request_id: uuid.UUID) -> DeletionRequest:
        row = self.deletions.lock(principal.tenant_id, request_id)
        if row is None:
            raise ResourceNotFound("Deletion request not found")
        return row

    @staticmethod
    def _ensure_transition(current: DeletionRequestStatus, target: DeletionRequestStatus) -> None:
        if target not in _ALLOWED_TRANSITIONS.get(current, frozenset()):
            raise DomainError(
                f"Illegal deletion transition {current.value} -> {target.value}",
                details={"code": "INVALID_STATE_TRANSITION"},
            )

    @staticmethod
    def _dto(row: DeletionRequest) -> DeletionRequestDto:
        return DeletionRequestDto(
            request_id=str(row.id),
            resource_type=row.resource_type,  # type: ignore[arg-type]
            status=row.status,  # type: ignore[arg-type]
            requested_by=str(row.requested_by),
            reason=row.reason,
            legal_basis=row.legal_basis,
            retention_policy_version=row.retention_policy_version,
            approval_note=row.approval_note,
            approved_by=str(row.approved_by) if row.approved_by else None,
            approved_at=row.approved_at,
            rejection_reason=row.rejection_reason,
            rejected_by=str(row.rejected_by) if row.rejected_by else None,
            rejected_at=row.rejected_at,
            executed_by=str(row.executed_by) if row.executed_by else None,
            executed_at=row.executed_at,
            result=row.result_json,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
