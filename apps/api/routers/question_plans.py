"""Question plan read + user controls (US4)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import QuestionPlanPatchRequest, QuestionPlanResponse
from roster_agent.application.services.presenters import question_plan_response
from roster_agent.domain.catalog import CRITICAL_FIELD_CODES
from roster_agent.domain.errors import ResourceNotFound

router = APIRouter(tags=["question-plan"])


def _plan(context: RequestContext, session_id: uuid.UUID) -> QuestionPlanResponse:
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


@router.get("/sessions/{session_id}/question-plan", response_model=QuestionPlanResponse)
def get_question_plan(session_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> QuestionPlanResponse:
    return _plan(context, session_id)


@router.patch("/sessions/{session_id}/question-plan", response_model=QuestionPlanResponse)
def patch_question_plan(
    session_id: uuid.UUID,
    payload: QuestionPlanPatchRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> QuestionPlanResponse:
    session = context.services.sessions.lock_or_raise(context.principal.tenant_id, session_id)
    context.services.authz.ensure_can_write(context.principal, session)
    context.services.question_plans.apply_action(
        session,
        action=payload.action,
        question_ids=payload.question_ids,
        expected_plan_revision=payload.expected_question_plan_revision,
        reason=payload.reason,
    )
    context.services.events.emit(
        session,
        "question_plan.updated",
        {
            "plan_revision": session.question_plan_revision,
            "action": payload.action.value,
            "question_ids": payload.question_ids[:50],
        },
    )
    context.services.audit.record(
        tenant_id=session.tenant_id,
        actor_user_id=context.principal.user_id,
        action="question_plan.updated",
        resource_type="SESSION",
        resource_id=session.id,
        request_id=request_id_of(request),
        after={"action": payload.action.value, "question_ids": payload.question_ids[:50]},
    )
    return _plan(context, session_id)
