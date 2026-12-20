"""Question plan read-only endpoint (US4)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.api_models import QuestionPlanResponse
from roster_agent.application.services.presenters import question_plan_response
from roster_agent.domain.catalog import CRITICAL_FIELD_CODES
from roster_agent.domain.errors import ResourceNotFound

router = APIRouter(tags=["question-plan"])


@router.get("/sessions/{session_id}/question-plan", response_model=QuestionPlanResponse)
def get_question_plan(session_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> QuestionPlanResponse:
    session = context.services.sessions.get(context.principal.tenant_id, session_id)
    if session is None:
        raise ResourceNotFound("Session not found")
    context.services.authz.ensure_can_read(context.principal, session)
    nodes = context.services.nodes.list_for_session(session.tenant_id, session.id)
    selection = context.services.question_plans.next_question(session, critical_fields=CRITICAL_FIELD_CODES)
    return question_plan_response(
        plan_revision=session.question_plan_revision,
        nodes=nodes,
        next_question_id=selection.main.question_id if selection else None,
        next_question_text=selection.main.text_zh if selection else None,
    )
