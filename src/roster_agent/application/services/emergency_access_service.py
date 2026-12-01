"""Emergency access workflow (T159, approved 2026-12-01).

``PLATFORM_ADMIN`` requests read access to one resource; a *different* platform
admin approves; the requester executes one read within a 15-minute window.  The
request is tenant-owned and RLS-protected, so the MVP requires the platform admin
to have an active membership in the target tenant.  Every step is audited, and
the execute step writes ``admin.emergency_access`` with ``result_status`` and
``source_ip``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from roster_agent.application.dto.api_models import (
    CreateEmergencyAccessRequest,
    EmergencyAccessDecisionRequest,
    EmergencyAccessDto,
    EmergencyAccessExecuteResponse,
    ExecuteEmergencyAccessRequest,
)
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.report_service import ReportService
from roster_agent.application.services.requirement_service import RequirementService
from roster_agent.application.services.session_service import SessionService
from roster_agent.domain.enums import (
    AuditResultStatus,
    EmergencyAccessResourceType,
    EmergencyAccessStatus,
)
from roster_agent.domain.errors import (
    AuthorizationDenied,
    DomainError,
    ResourceNotFound,
    VersionConflict,
)
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.emergency import EmergencyAccessRequest
from roster_agent.infrastructure.db.repositories.emergency_repository import (
    EmergencyAccessRepository,
)
from roster_agent.infrastructure.db.repositories.report_repository import ReportRepository
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository

GRANT_TTL = timedelta(minutes=15)


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    response: EmergencyAccessExecuteResponse
    error_code: str | None = None
    http_status: int = 200

    @property
    def ok(self) -> bool:
        return self.error_code is None


class EmergencyAccessService:
    def __init__(
        self,
        *,
        requests: EmergencyAccessRepository,
        sessions: SessionRepository,
        requirements: RequirementRepository,
        reports: ReportRepository,
        session_service: SessionService,
        requirement_service: RequirementService,
        report_service: ReportService,
        audit: AuditService,
        authz: AuthorizationService,
    ) -> None:
        self.requests = requests
        self.sessions = sessions
        self.requirements = requirements
        self.reports = reports
        self.session_service = session_service
        self.requirement_service = requirement_service
        self.report_service = report_service
        self.audit = audit
        self.authz = authz

    # -- request -------------------------------------------------------------
    def create(
        self,
        principal: Principal,
        payload: CreateEmergencyAccessRequest,
        *,
        idempotency_key: str,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> EmergencyAccessDto:
        self.authz.ensure_platform_admin(principal)
        existing = self.requests.by_idempotency(
            principal.tenant_id, principal.user_id, idempotency_key
        )
        if existing is not None:
            return self._dto(existing)
        if not self._resource_exists(principal.tenant_id, payload.resource_type, payload.resource_id):
            raise ResourceNotFound("Resource not found")
        row = EmergencyAccessRequest(
            tenant_id=principal.tenant_id,
            resource_type=payload.resource_type.value,
            resource_id=payload.resource_id,
            reason=payload.reason,
            requested_by=principal.user_id,
            status=EmergencyAccessStatus.PENDING_APPROVAL.value,
            idempotency_key=idempotency_key,
        )
        self.requests.add(row)
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="emergency_access.requested",
            resource_type="EMERGENCY_ACCESS",
            resource_id=row.id,
            request_id=request_id,
            source_ip=source_ip,
            after={
                "resource_type": row.resource_type,
                "resource_id": str(row.resource_id),
                "status": row.status,
            },
        )
        return self._dto(row)

    def get(self, principal: Principal, request_id: uuid.UUID) -> EmergencyAccessDto:
        self.authz.ensure_platform_admin(principal)
        row = self.requests.get(principal.tenant_id, request_id)
        if row is None:
            raise ResourceNotFound("Emergency access request not found")
        return self._dto(row)

    # -- decisions -----------------------------------------------------------
    def approve(
        self,
        principal: Principal,
        request_id: uuid.UUID,
        payload: EmergencyAccessDecisionRequest,
        *,
        request_id_header: str | None = None,
        source_ip: str | None = None,
    ) -> EmergencyAccessDto:
        row = self._load_locked(principal, request_id)
        self._ensure_expected_status(row, payload.expected_status)
        self._ensure_decision_role(principal, row)
        now = datetime.now(UTC)
        row.status = EmergencyAccessStatus.APPROVED.value
        row.approved_by = principal.user_id
        row.decision_note = payload.decision_note
        row.decided_at = now
        row.granted_at = now
        expires_at = now + GRANT_TTL
        row.expires_at = expires_at
        self.requests.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="emergency_access.approved",
            resource_type="EMERGENCY_ACCESS",
            resource_id=row.id,
            request_id=request_id_header,
            source_ip=source_ip,
            before={"status": EmergencyAccessStatus.PENDING_APPROVAL.value},
            after={
                "status": row.status,
                "expires_at": expires_at.isoformat(),
            },
        )
        return self._dto(row)

    def reject(
        self,
        principal: Principal,
        request_id: uuid.UUID,
        payload: EmergencyAccessDecisionRequest,
        *,
        request_id_header: str | None = None,
        source_ip: str | None = None,
    ) -> EmergencyAccessDto:
        row = self._load_locked(principal, request_id)
        self._ensure_expected_status(row, payload.expected_status)
        self._ensure_decision_role(principal, row)
        row.status = EmergencyAccessStatus.REJECTED.value
        row.approved_by = principal.user_id
        row.decision_note = payload.decision_note
        row.decided_at = datetime.now(UTC)
        self.requests.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="emergency_access.rejected",
            resource_type="EMERGENCY_ACCESS",
            resource_id=row.id,
            request_id=request_id_header,
            source_ip=source_ip,
            before={"status": EmergencyAccessStatus.PENDING_APPROVAL.value},
            after={"status": row.status, "decision_note": row.decision_note},
        )
        return self._dto(row)

    # -- execute -------------------------------------------------------------
    def execute(
        self,
        principal: Principal,
        request_id: uuid.UUID,
        payload: ExecuteEmergencyAccessRequest,
        *,
        request_id_header: str | None = None,
        source_ip: str | None = None,
    ) -> ExecutionResult:
        row = self._load_locked(principal, request_id)
        self._ensure_expected_status(row, payload.expected_status)
        if row.status != EmergencyAccessStatus.APPROVED.value:
            raise DomainError(
                "Emergency access request is not approved",
                details={"code": "INVALID_STATE_TRANSITION", "status": row.status},
            )
        now = datetime.now(UTC)
        if row.expires_at is None or row.expires_at <= now:
            row.status = EmergencyAccessStatus.EXPIRED.value
            self.requests.session.flush()
            self._audit_access(
                principal,
                row,
                result=AuditResultStatus.FAILURE,
                reason="EXPIRED",
                request_id_header=request_id_header,
                source_ip=source_ip,
            )
            return ExecutionResult(
                response=EmergencyAccessExecuteResponse(
                    request=self._dto(row), resource={}
                ),
                error_code="EMERGENCY_ACCESS_EXPIRED",
                http_status=409,
            )

        try:
            resource = self._resource(row)
        except ResourceNotFound:
            row.status = EmergencyAccessStatus.EXPIRED.value
            self.requests.session.flush()
            self._audit_access(
                principal,
                row,
                result=AuditResultStatus.FAILURE,
                reason="RESOURCE_NOT_FOUND",
                request_id_header=request_id_header,
                source_ip=source_ip,
            )
            return ExecutionResult(
                response=EmergencyAccessExecuteResponse(
                    request=self._dto(row), resource={}
                ),
                error_code="RESOURCE_NOT_FOUND",
                http_status=404,
            )

        row.status = EmergencyAccessStatus.EXPIRED.value  # single use
        row.executed_by = principal.user_id
        row.executed_at = now
        self.requests.session.flush()
        self._audit_access(
            principal,
            row,
            result=AuditResultStatus.SUCCESS,
            reason=None,
            request_id_header=request_id_header,
            source_ip=source_ip,
        )
        return ExecutionResult(
            response=EmergencyAccessExecuteResponse(request=self._dto(row), resource=resource)
        )

    # -- helpers -------------------------------------------------------------
    def _load_locked(
        self, principal: Principal, request_id: uuid.UUID
    ) -> EmergencyAccessRequest:
        self.authz.ensure_platform_admin(principal)
        row = self.requests.lock(principal.tenant_id, request_id)
        if row is None:
            raise ResourceNotFound("Emergency access request not found")
        return row

    @staticmethod
    def _ensure_expected_status(
        row: EmergencyAccessRequest, expected: EmergencyAccessStatus
    ) -> None:
        if row.status != expected.value:
            raise VersionConflict(
                "Emergency access request status changed",
                details={"expected": expected.value, "actual": row.status},
            )

    @staticmethod
    def _ensure_decision_role(principal: Principal, row: EmergencyAccessRequest) -> None:
        if row.status != EmergencyAccessStatus.PENDING_APPROVAL.value:
            raise DomainError(
                "Only a pending request can be decided",
                details={"code": "INVALID_STATE_TRANSITION", "status": row.status},
            )
        if row.requested_by == principal.user_id:
            raise AuthorizationDenied(
                "A requester may not approve or reject their own emergency access request"
            )

    def _resource_exists(
        self,
        tenant_id: uuid.UUID,
        resource_type: EmergencyAccessResourceType,
        resource_id: uuid.UUID,
    ) -> bool:
        if resource_type is EmergencyAccessResourceType.SESSION:
            return self.sessions.get(tenant_id, resource_id) is not None
        if resource_type is EmergencyAccessResourceType.REQUIREMENT:
            return self.requirements.get(tenant_id, resource_id) is not None
        return self.reports.snapshot(tenant_id, resource_id) is not None

    def _resource(self, row: EmergencyAccessRequest) -> dict[str, Any]:
        resource_type = EmergencyAccessResourceType(row.resource_type)
        if resource_type is EmergencyAccessResourceType.SESSION:
            return self.session_service.emergency_detail(row.tenant_id, row.resource_id)
        if resource_type is EmergencyAccessResourceType.REQUIREMENT:
            detail = self.requirement_service.emergency_detail(row.tenant_id, row.resource_id)
            return detail.model_dump(mode="json")
        return self.report_service.emergency_get(row.tenant_id, row.resource_id).model_dump(
            mode="json"
        )

    def _audit_access(
        self,
        principal: Principal,
        row: EmergencyAccessRequest,
        *,
        result: AuditResultStatus,
        reason: str | None,
        request_id_header: str | None,
        source_ip: str | None,
    ) -> None:
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="admin.emergency_access",
            resource_type="EMERGENCY_ACCESS",
            resource_id=row.id,
            request_id=request_id_header,
            source_ip=source_ip,
            result_status=result,
            after={
                "resource_type": row.resource_type,
                "resource_id": str(row.resource_id),
                "status": row.status,
                "reason": reason,
            },
        )

    @staticmethod
    def _dto(row: EmergencyAccessRequest) -> EmergencyAccessDto:
        return EmergencyAccessDto(
            request_id=str(row.id),
            resource_type=EmergencyAccessResourceType(row.resource_type),
            resource_id=str(row.resource_id),
            reason=row.reason,
            status=EmergencyAccessStatus(row.status),
            requested_by=str(row.requested_by),
            approved_by=str(row.approved_by) if row.approved_by else None,
            decision_note=row.decision_note,
            decided_at=row.decided_at,
            granted_at=row.granted_at,
            expires_at=row.expires_at,
            executed_by=str(row.executed_by) if row.executed_by else None,
            executed_at=row.executed_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
