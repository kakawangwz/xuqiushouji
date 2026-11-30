"""Conflict list and resolution (US5)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import ConflictDto, ConflictListResponse, ResolveConflictRequest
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


@router.post("/conflicts/{conflict_id}/resolve", response_model=ConflictDto)
def resolve_conflict(
    conflict_id: uuid.UUID,
    payload: ResolveConflictRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> ConflictDto:
    return context.services.conflict_service.resolve(
        context.principal, conflict_id, payload, request_id=request_id_of(request)
    )
