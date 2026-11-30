"""Analysis feedback (MARKED_CORRECT / IGNORED / NEEDS_REVIEW).

Feedback never changes requirement confirmation state (rest-api.md §2.3).
"""

from __future__ import annotations

import uuid

from roster_agent.application.dto.api_models import AnalysisFeedbackRequest
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.domain.errors import ResourceNotFound
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.analysis import AnalysisFeedback
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository


class AnalysisFeedbackService:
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

    def add(self, principal: Principal, analysis_id: uuid.UUID, request: AnalysisFeedbackRequest) -> dict:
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
        feedback = self.analyses.add_feedback(
            AnalysisFeedback(
                tenant_id=principal.tenant_id,
                analysis_id=analysis.id,
                actor_user_id=principal.user_id,
                feedback_type=request.feedback_type.value,
                comment=request.comment,
            )
        )
        return {
            "feedback_id": str(feedback.id),
            "analysis_id": str(feedback.analysis_id),
            "feedback_type": feedback.feedback_type,
            "created_at": feedback.created_at,
        }
