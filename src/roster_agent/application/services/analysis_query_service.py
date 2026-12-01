"""Right-hand panel read model (FR-009)."""

from __future__ import annotations

import uuid

from roster_agent.application.dto.analysis_dto import (
    AnalysisAmbiguityDto,
    AnalysisAttemptDto,
    AnalysisCorrectionDto,
    AnalysisFieldDto,
    AnalysisResponse,
)
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.field_display import format_field_value
from roster_agent.domain.catalog import get_catalog
from roster_agent.domain.enums import DIMENSION_LABELS_ZH, DimensionCode, FieldStatus, Intent
from roster_agent.domain.errors import ResourceNotFound
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.analysis import ExtractedField, MessageAnalysis
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository


class AnalysisQueryService:
    def __init__(
        self,
        *,
        analyses: AnalysisRepository,
        messages: MessageRepository,
        sessions: SessionRepository,
        requirements: RequirementRepository,
        authz: AuthorizationService,
    ) -> None:
        self.analyses = analyses
        self.messages = messages
        self.sessions = sessions
        self.requirements = requirements
        self.authz = authz

    def get(self, principal: Principal, message_id: uuid.UUID) -> AnalysisResponse:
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
            succeeded = [a for a in attempts if a.analysis_status == "SUCCEEDED"]
            current = succeeded[-1] if succeeded else attempts[-1]
        return AnalysisResponse(message_id=str(message_id), current=current, history=attempts)

    def _attempt(self, principal: Principal, row: MessageAnalysis) -> AnalysisAttemptDto:
        fields = self.analyses.fields_for(principal.tenant_id, row.id)
        corrections = self.analyses.corrections_for(principal.tenant_id, row.id)
        proposal = row.proposal_json or {}
        catalog = get_catalog()
        field_dtos = []
        for field in fields:
            definition = catalog.get(field.field_code) if field.field_code in catalog else None
            field_dtos.append(
                AnalysisFieldDto(
                    extracted_field_id=str(field.id),
                    dimension_code=field.dimension_code,
                    dimension_label=DIMENSION_LABELS_ZH.get(
                        DimensionCode(field.dimension_code), field.dimension_code
                    ),
                    field_code=field.field_code,
                    label_zh=definition.label_zh if definition else None,
                    raw_text=field.raw_text,
                    raw_value=field.raw_value_json,
                    normalized_value=field.normalized_value_json,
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
                    ambiguities=self._field_ambiguities(proposal, field),
                )
            )
        ambiguities = [
            AnalysisAmbiguityDto(
                dimension_code=str(item.get("dimension", "")),
                field_code=str(item.get("field_code", "")),
                reason=str(item.get("reason", "")),
            )
            for item in proposal.get("ambiguities", [])
            if isinstance(item, dict)
        ]
        return AnalysisAttemptDto(
            analysis_id=str(row.id),
            message_id=str(row.message_id),
            attempt_no=row.attempt_no,
            analysis_status=row.analysis_status,
            schema_version=row.schema_version,
            primary_intent=row.primary_intent,
            secondary_intents=list(row.secondary_intents_json or []),
            operation_types=self._operation_types(row),
            related_requirement_display_nos=[
                str(item.get("display_no"))
                for item in proposal.get("requirement_references", [])
                if isinstance(item, dict) and item.get("display_no")
            ],
            dimensions=sorted({f.dimension_code for f in fields}),
            fields=field_dtos,
            ambiguities=ambiguities,
            risk_flags=list(proposal.get("risk_flags", [])),
            next_action=self._next_action(row, fields, ambiguities),
            model_provider=row.model_provider,
            model_name=row.model_name,
            prompt_version=row.prompt_version,
            base_session_revision=row.base_session_revision,
            created_at=row.created_at,
            corrections=[
                AnalysisCorrectionDto(
                    correction_id=str(c.id),
                    extracted_field_id=str(c.extracted_field_id),
                    old_value=c.old_value_json,
                    new_value=c.new_value_json,
                    reason=c.reason,
                    actor_user_id=str(c.actor_user_id),
                    created_at=c.created_at,
                )
                for c in corrections
            ],
        )

    @staticmethod
    def _field_ambiguities(proposal: dict, field: ExtractedField) -> list[str]:
        messages: list[str] = []
        for item in proposal.get("field_proposals", []):
            if (
                isinstance(item, dict)
                and item.get("field_code") == field.field_code
                and item.get("source_start_utf16") == field.source_start_utf16
            ):
                messages.extend(str(x) for x in item.get("ambiguities", []))
        return messages

    @staticmethod
    def _operation_types(row: MessageAnalysis) -> list[str]:
        intents = {row.primary_intent, *(row.secondary_intents_json or [])}
        mapping = {
            Intent.ADD_REQUIREMENT.value: "CREATE",
            Intent.MODIFY_REQUIREMENT.value: "UPDATE",
            Intent.WITHDRAW_REQUIREMENT.value: "WITHDRAW",
            Intent.CONFIRM_REQUIREMENT.value: "CONFIRM_SUGGESTION",
            Intent.DEFER.value: "DEFER",
            Intent.SKIP.value: "SKIP",
            Intent.PAUSE_LISTEN.value: "LISTEN",
            Intent.REPORT.value: "REPORT_SUGGESTION",
        }
        return sorted({mapping[i] for i in intents if i in mapping})

    @staticmethod
    def _next_action(
        row: MessageAnalysis, fields: list[ExtractedField], ambiguities: list[AnalysisAmbiguityDto]
    ) -> str:
        if row.primary_intent == Intent.OFF_TOPIC.value:
            return "REDIRECT_TO_SCOPE"
        if row.primary_intent == Intent.OUT_OF_SCOPE.value:
            return "EXPLAIN_BOUNDARY"
        if row.primary_intent == Intent.SENSITIVE_PRIVACY.value:
            return "REFUSE_AND_REDIRECT"
        if ambiguities or any(f.field_status == FieldStatus.TO_CLARIFY.value for f in fields):
            return "CLARIFY_FIELD"
        if any(f.field_status == FieldStatus.TO_CONFIRM.value for f in fields):
            return "CONFIRM_REQUIREMENT"
        if row.primary_intent == Intent.CONFIRM_REQUIREMENT.value:
            return "SUGGEST_CONFIRMATION"
        return "CONTINUE_DIALOGUE"
