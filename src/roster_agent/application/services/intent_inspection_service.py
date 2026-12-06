"""Read-only intent inspection for the right-hand panel (FR-009)."""

from __future__ import annotations

import uuid

from roster_agent.application.dto.intent_analysis_dto import (
    IntentAmbiguityDto,
    IntentAnalysisAttemptDto,
    IntentAnalysisResponse,
    IntentFieldDto,
)
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.field_display import format_field_value
from roster_agent.domain.catalog import get_catalog
from roster_agent.domain.enums import DIMENSION_LABELS_ZH, DimensionCode
from roster_agent.domain.errors import ResourceNotFound
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.analysis import MessageAnalysis
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository


class IntentInspectionService:
    def __init__(
        self,
        *,
        analyses: AnalysisRepository,
        messages: MessageRepository,
        sessions: SessionRepository,
        authz: AuthorizationService,
    ) -> None:
        self.analyses = analyses
        self.messages = messages
        self.sessions = sessions
        self.authz = authz

    def get(self, principal: Principal, message_id: uuid.UUID) -> IntentAnalysisResponse:
        message = self.messages.get(principal.tenant_id, message_id)
        if message is None:
            raise ResourceNotFound("Message not found")
        session = self.sessions.get(principal.tenant_id, message.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)

        history = self.analyses.history_for_message(principal.tenant_id, message_id)
        attempts = [self._attempt(principal, row) for row in history]
        current = None
        if attempts:
            succeeded = [attempt for attempt in attempts if attempt.analysis_status == "SUCCEEDED"]
            current = succeeded[-1] if succeeded else attempts[-1]
        return IntentAnalysisResponse(
            message_id=str(message_id),
            current=current,
            history=attempts,
        )

    def _attempt(self, principal: Principal, row: MessageAnalysis) -> IntentAnalysisAttemptDto:
        fields = self.analyses.fields_for(principal.tenant_id, row.id)
        proposal = row.proposal_json or {}
        catalog = get_catalog()
        field_dtos: list[IntentFieldDto] = []
        for field in fields:
            definition = catalog.get(field.field_code) if field.field_code in catalog else None
            field_dtos.append(
                IntentFieldDto(
                    extracted_field_id=str(field.id),
                    dimension_code=field.dimension_code,
                    dimension_label=DIMENSION_LABELS_ZH.get(
                        DimensionCode(field.dimension_code), field.dimension_code
                    ),
                    field_code=field.field_code,
                    label_zh=definition.label_zh if definition else None,
                    raw_text=field.raw_text,
                    display_value=format_field_value(
                        normalized_value=field.normalized_value_json,
                        raw_value=field.raw_value_json,
                        raw_text=field.raw_text,
                        value_type=field.value_type,
                        unit_code=field.unit_code,
                    ),
                    value_type=field.value_type,
                    unit_code=field.unit_code,
                    scope=field.scope_json or {},
                    constraint_type=field.constraint_type,
                    confidence_level=field.confidence_level,
                    field_status=field.field_status,
                    source_start_utf16=field.source_start_utf16,
                    source_end_utf16=field.source_end_utf16,
                    critical=bool(definition.critical) if definition else False,
                )
            )
        ambiguities = [
            IntentAmbiguityDto(
                dimension_code=str(item.get("dimension", "")),
                field_code=str(item.get("field_code", "")),
                reason=str(item.get("reason", "")),
            )
            for item in proposal.get("ambiguities", [])
            if isinstance(item, dict)
        ]
        return IntentAnalysisAttemptDto(
            analysis_id=str(row.id),
            message_id=str(row.message_id),
            attempt_no=row.attempt_no,
            analysis_status=row.analysis_status,
            schema_version=row.schema_version,
            primary_intent=row.primary_intent,
            secondary_intents=list(row.secondary_intents_json or []),
            dimensions=sorted({field.dimension_code for field in fields}),
            fields=field_dtos,
            ambiguities=ambiguities,
            risk_flags=[str(item) for item in proposal.get("risk_flags", [])],
            model_provider=row.model_provider,
            model_name=row.model_name,
            prompt_version=row.prompt_version,
            created_at=row.created_at,
        )
