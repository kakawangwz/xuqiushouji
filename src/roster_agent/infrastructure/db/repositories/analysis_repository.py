"""Analysis, extracted-field, correction and feedback persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from roster_agent.infrastructure.db.models.analysis import (
    AnalysisCorrection,
    AnalysisFeedback,
    ExtractedField,
    MessageAnalysis,
)
from roster_agent.infrastructure.db.models.job import LlmCall
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class AnalysisRepository(BaseRepository[MessageAnalysis]):
    model = MessageAnalysis

    def next_attempt_no(self, tenant_id: uuid.UUID, message_id: uuid.UUID) -> int:
        stmt = (
            select(MessageAnalysis.attempt_no)
            .where(
                MessageAnalysis.tenant_id == tenant_id,
                MessageAnalysis.message_id == message_id,
            )
            .order_by(MessageAnalysis.attempt_no.desc())
            .limit(1)
        )
        current = self.session.execute(stmt).scalar_one_or_none()
        return (current or 0) + 1

    def latest_for_message(self, tenant_id: uuid.UUID, message_id: uuid.UUID) -> MessageAnalysis | None:
        stmt = (
            select(MessageAnalysis)
            .where(
                MessageAnalysis.tenant_id == tenant_id,
                MessageAnalysis.message_id == message_id,
            )
            .order_by(MessageAnalysis.attempt_no.desc())
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def history_for_message(self, tenant_id: uuid.UUID, message_id: uuid.UUID) -> list[MessageAnalysis]:
        stmt = (
            select(MessageAnalysis)
            .where(
                MessageAnalysis.tenant_id == tenant_id,
                MessageAnalysis.message_id == message_id,
            )
            .order_by(MessageAnalysis.attempt_no.asc())
        )
        return list(self.session.execute(stmt).scalars())

    def fields_for(self, tenant_id: uuid.UUID, analysis_id: uuid.UUID) -> list[ExtractedField]:
        stmt = (
            select(ExtractedField)
            .where(
                ExtractedField.tenant_id == tenant_id,
                ExtractedField.analysis_id == analysis_id,
            )
            .order_by(ExtractedField.created_at, ExtractedField.field_code)
        )
        return list(self.session.execute(stmt).scalars())

    def field_by_id(self, tenant_id: uuid.UUID, field_id: uuid.UUID) -> ExtractedField | None:
        stmt = select(ExtractedField).where(
            ExtractedField.tenant_id == tenant_id, ExtractedField.id == field_id
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def corrections_for(self, tenant_id: uuid.UUID, analysis_id: uuid.UUID) -> list[AnalysisCorrection]:
        stmt = (
            select(AnalysisCorrection)
            .where(
                AnalysisCorrection.tenant_id == tenant_id,
                AnalysisCorrection.analysis_id == analysis_id,
            )
            .order_by(AnalysisCorrection.created_at)
        )
        return list(self.session.execute(stmt).scalars())

    def add_correction(self, correction: AnalysisCorrection) -> AnalysisCorrection:
        self.session.add(correction)
        self.session.flush()
        return correction

    def add_feedback(self, feedback: AnalysisFeedback) -> AnalysisFeedback:
        self.session.add(feedback)
        self.session.flush()
        return feedback

    def add_llm_call(self, row: LlmCall) -> LlmCall:
        """Operational metadata only: tokens/latency/prompt hash -- no message text."""
        self.session.add(row)
        self.session.flush()
        return row
