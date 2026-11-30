"""Evidence creation with span verification (invariant 4, constitution I)."""

from __future__ import annotations

import uuid

from roster_agent.domain.enums import EvidenceType
from roster_agent.domain.errors import EvidenceRequired
from roster_agent.domain.text import ensure_span_matches, slice_utf16
from roster_agent.infrastructure.db.models.analysis import ExtractedField, MessageAnalysis
from roster_agent.infrastructure.db.models.evidence import Evidence
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.repositories.evidence_repository import EvidenceRepository


class EvidenceService:
    def __init__(self, evidences: EvidenceRepository) -> None:
        self.evidences = evidences

    def for_extracted_field(
        self,
        *,
        requirement_id: uuid.UUID,
        requirement_version_no: int,
        message: Message,
        analysis: MessageAnalysis,
        field: ExtractedField,
    ) -> Evidence:
        content = message.content_redacted
        try:
            ensure_span_matches(
                content,
                raw_text=field.raw_text,
                start=field.source_start_utf16,
                end=field.source_end_utf16,
                field_code=field.field_code,
            )
        except EvidenceRequired:
            # A proposal whose quote cannot be located is never allowed to
            # become a valid requirement field.
            raise
        evidence = Evidence(
            tenant_id=message.tenant_id,
            requirement_id=requirement_id,
            requirement_version_no=requirement_version_no,
            evidence_type=EvidenceType.USER_MESSAGE.value,
            source_message_id=message.id,
            source_analysis_id=analysis.id,
            source_extracted_field_id=field.id,
            source_start_utf16=field.source_start_utf16,
            source_end_utf16=field.source_end_utf16,
            quote_redacted=slice_utf16(content, field.source_start_utf16, field.source_end_utf16),
            actor_user_id=message.actor_user_id,
        )
        return self.evidences.add(evidence)

    def for_confirmation(
        self,
        *,
        tenant_id: uuid.UUID,
        requirement_id: uuid.UUID,
        version_no: int,
        confirmed_by: uuid.UUID,
        note: str | None,
    ) -> Evidence:
        evidence = Evidence(
            tenant_id=tenant_id,
            requirement_id=requirement_id,
            requirement_version_no=version_no,
            evidence_type=EvidenceType.USER_CONFIRMATION.value,
            actor_user_id=confirmed_by,
            quote_redacted=note or "用户确认",
        )
        return self.evidences.add(evidence)

    def for_ai_suggestion(
        self,
        *,
        tenant_id: uuid.UUID,
        requirement_id: uuid.UUID,
        version_no: int,
        analysis_id: uuid.UUID,
        message_id: uuid.UUID,
    ) -> Evidence:
        evidence = Evidence(
            tenant_id=tenant_id,
            requirement_id=requirement_id,
            requirement_version_no=version_no,
            evidence_type=EvidenceType.AI_SUGGESTION.value,
            source_message_id=message_id,
            source_analysis_id=analysis_id,
        )
        return self.evidences.add(evidence)

    def ensure_confirmation_is_valid(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID, version_no: int
    ) -> None:
        if not self.evidences.has_confirmation_evidence(tenant_id, requirement_id, version_no):
            raise EvidenceRequired(
                "Confirmation evidence must be bound to the confirmed version",
                details={"requirement_id": str(requirement_id), "version_no": version_no},
            )
