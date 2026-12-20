"""Conflict list endpoint (US5)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.api_models import ConflictListResponse
from roster_agent.domain.errors import ResourceNotFound

router = APIRouter(tags=["conflicts"])


@router.get("/sessions/{session_id}/conflicts", response_model=ConflictListResponse)
def list_conflicts(
    session_id: uuid.UUID,
    context: RequestContext = Depends(ctx),
    status_filter: list[str] | None = Query(default=None, alias="status"),
    impact_level: list[str] | None = Query(default=None),
) -> ConflictListResponse:
    session = context.services.sessions.get(context.principal.tenant_id, session_id)
    if session is None:
        raise ResourceNotFound("Session not found")
    context.services.authz.ensure_can_read(context.principal, session)
    items = context.services.conflict_service.list_for_session(context.principal, session)
    if status_filter:
        items = [item for item in items if item.status.value in status_filter]
    if impact_level:
        items = [item for item in items if item.impact_level.value in impact_level]
    return ConflictListResponse(items=items)
