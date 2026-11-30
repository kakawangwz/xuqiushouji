"""Field corrections and the explicit apply-to-requirement flow (FR-017).

A correction always appends to ``analysis_corrections``; the original analysis is
never mutated.  A requirement version is created only when the caller passes
``apply_to_requirement_id`` *and* the expected version still matches.
"""

from __future__ import annotations

import uuid

from roster_agent.application.dto.analysis_dto import CorrectionRequest, CorrectionResponse
from roster_agent.application.dto.api_models import PatchFieldValue, PatchRequirementRequest
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.requirement_service import RequirementService
from roster_agent.domain.enums import ConstraintType, ValueType
from roster_agent.domain.errors import DomainError, ResourceNotFound
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.analysis import AnalysisCorrection
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository


class AnalysisCorrectionService:
    def __init__(
        self,
        *,
        analyses: AnalysisRepository,
        messages: MessageRepository,
        sessions: SessionRepository,
        requirements: RequirementRepository,
        requirement_service: RequirementService,
        events: EventService,
        authz: AuthorizationService,
        audit: AuditService,
    ) -> None:
        self.analyses = analyses
        self.messages = messages
        self.sessions = sessions
        self.requirements = requirements
        self.requirement_service = requirement_service
        self.events = events
        self.authz = authz
        self.audit = audit

    def correct(
        self,
        principal: Principal,
        analysis_id: uuid.UUID,
        request: CorrectionRequest,
        *,
        source_ip: str | None = None,
    ) -> CorrectionResponse:
        analysis = self.analyses.get(principal.tenant_id, analysis_id)
        if analysis is None:
            raise ResourceNotFound("Analysis not found")
        message = self.messages.get(principal.tenant_id, analysis.message_id)
        if message is None:
            raise ResourceNotFound("Message not found")
        session = self.sessions.get(principal.tenant_id, message.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_write(principal, session)
        field = self.analyses.field_by_id(principal.tenant_id, uuid.UUID(request.extracted_field_id))
        if field is None or field.analysis_id != analysis.id:
            raise ResourceNotFound("Extracted field not found in this analysis")
        if request.apply_to_requirement_id and request.expected_requirement_version is None:
            raise DomainError(
                "Applying a correction requires expected_requirement_version",
                details={"code": "EXPECTED_VERSION_REQUIRED"},
            )
        correction = self.analyses.add_correction(
            AnalysisCorrection(
                tenant_id=principal.tenant_id,
                analysis_id=analysis.id,
                extracted_field_id=field.id,
                old_value_json=field.normalized_value_json,
                new_value_json=request.new_value,
                reason=request.reason,
                actor_user_id=principal.user_id,
            )
        )
        applied_requirement_id: str | None = None
        applied_version_no: int | None = None
        if request.apply_to_requirement_id:
            requirement_id = uuid.UUID(request.apply_to_requirement_id)
            patched = self.requirement_service.update(
                principal,
                requirement_id,
                PatchRequirementRequest(
                    expected_version=int(request.expected_requirement_version or 0),
                    change_reason=request.reason or "右侧字段纠正",
                    fields=[
                        PatchFieldValue(
                            field_code=field.field_code,
                            normalized_value=request.new_value,
                            value_type=ValueType(field.value_type),
                            unit_code=request.new_unit_code or field.unit_code,
                            scope=request.new_scope or (field.scope_json or {}),
                            constraint_type=ConstraintType(field.constraint_type),
                            field_status=field.field_status,
                        )
                    ],
                ),
                source_ip=source_ip,
            )
            applied_requirement_id = str(patched.id)
            applied_version_no = patched.current_version
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="analysis.correction",
            resource_type="ANALYSIS",
            resource_id=analysis.id,
            source_ip=source_ip,
            after={
                "correction_id": str(correction.id),
                "extracted_field_id": str(field.id),
                "applied_requirement_id": applied_requirement_id,
                "applied_version_no": applied_version_no,
            },
        )
        self.events.emit(
            session,
            "analysis.corrected",
            {
                "analysis_id": str(analysis.id),
                "correction_id": str(correction.id),
                "revision": session.revision,
            },
        )
        return CorrectionResponse(
            correction_id=str(correction.id),
            analysis_id=str(analysis.id),
            extracted_field_id=str(field.id),
            applied_requirement_id=applied_requirement_id,
            applied_version_no=applied_version_no,
        )
