"""Follow-up list and updates (US5)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.api_models import FollowUpDto, FollowUpListResponse, UpdateFollowUpRequest
from roster_agent.domain.errors import ResourceNotFound

router = APIRouter(tags=["follow-ups"])


@router.get("/sessions/{session_id}/follow-ups", response_model=FollowUpListResponse)
def list_follow_ups(
    session_id: uuid.UUID,
    context: RequestContext = Depends(ctx),
    status_filter: list[str] | None = Query(default=None, alias="status"),
) -> FollowUpListResponse:
    session = context.services.sessions.get(context.principal.tenant_id, session_id)
    if session is None:
        raise ResourceNotFound("Session not found")
    items = context.services.follow_up_service.list_for_session(
        context.principal, session, statuses=tuple(status_filter) if status_filter else None
    )
    return FollowUpListResponse(items=items)


@router.patch("/follow-ups/{follow_up_id}", response_model=FollowUpDto)
def update_follow_up(
    follow_up_id: uuid.UUID,
    payload: UpdateFollowUpRequest,
    context: RequestContext = Depends(ctx),
) -> FollowUpDto:
    return context.services.follow_up_service.update(context.principal, follow_up_id, payload)
