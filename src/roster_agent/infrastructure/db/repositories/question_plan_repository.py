"""Materialised session question nodes."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from roster_agent.infrastructure.db.models.question_plan import SessionQuestionNode
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class QuestionNodeRepository(BaseRepository[SessionQuestionNode]):
    model = SessionQuestionNode

    def list_for_session(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> list[SessionQuestionNode]:
        stmt = (
            select(SessionQuestionNode)
            .where(
                SessionQuestionNode.tenant_id == tenant_id,
                SessionQuestionNode.session_id == session_id,
            )
            .order_by(SessionQuestionNode.position, SessionQuestionNode.question_id)
        )
        return list(self.session.execute(stmt).scalars())

    def by_question_ids(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, question_ids: list[str]
    ) -> list[SessionQuestionNode]:
        stmt = select(SessionQuestionNode).where(
            SessionQuestionNode.tenant_id == tenant_id,
            SessionQuestionNode.session_id == session_id,
            SessionQuestionNode.question_id.in_(question_ids),
        )
        return list(self.session.execute(stmt).scalars())

    def for_dimension(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, dimension_code: str
    ) -> list[SessionQuestionNode]:
        stmt = select(SessionQuestionNode).where(
            SessionQuestionNode.tenant_id == tenant_id,
            SessionQuestionNode.session_id == session_id,
            SessionQuestionNode.dimension_code == dimension_code,
        )
        return list(self.session.execute(stmt).scalars())
