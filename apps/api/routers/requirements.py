"""Requirement ledger read-only endpoints (US1/US2)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.api_models import (
    RequirementDetailDto,
    RequirementListResponse,
    RequirementVersionDto,
)
from roster_agent.infrastructure.db.repositories.base import decode_cursor, encode_cursor

router = APIRouter(tags=["requirements"])

_MAX_PAGE = 100


@router.get("/sessions/{session_id}/requirements", response_model=RequirementListResponse)
def list_requirements(
    session_id: uuid.UUID,
    context: RequestContext = Depends(ctx),
    status_filter: list[str] | None = Query(default=None, alias="status"),
    authority_status: list[str] | None = Query(default=None),
    dimension: list[str] | None = Query(default=None),
    requirement_type: list[str] | None = Query(default=None),
    include_withdrawn: bool = Query(default=False),
    cursor: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=_MAX_PAGE),
) -> RequirementListResponse:
    service = context.services.requirement_service
    session = context.services.sessions.get(context.principal.tenant_id, session_id)
    from roster_agent.domain.errors import ResourceNotFound

    if session is None:
        raise ResourceNotFound("Session not found")
    context.services.authz.ensure_can_read(context.principal, session)
    items = service.summaries(context.principal.tenant_id, session_id, include_withdrawn=include_withdrawn)
    if status_filter:
        items = [item for item in items if item.status.value in status_filter]
    if authority_status:
        items = [item for item in items if item.authority_status.value in authority_status]
    if dimension:
        items = [item for item in items if item.dimension_code.value in dimension]
    if requirement_type:
        items = [item for item in items if item.requirement_type.value in requirement_type]
    stats = service.stats(context.principal.tenant_id, session_id)
    offset = 0
    decoded = decode_cursor(cursor)
    if decoded and isinstance(decoded.get("offset"), int):
        offset = max(0, int(decoded["offset"]))
    size = limit or 50
    page = items[offset : offset + size]
    next_cursor = encode_cursor({"offset": offset + size}) if offset + size < len(items) else None
    return RequirementListResponse(items=page, stats=stats, next_cursor=next_cursor)


@router.get("/requirements/{requirement_id}", response_model=RequirementDetailDto)
def get_requirement(
    requirement_id: uuid.UUID, context: RequestContext = Depends(ctx)
) -> RequirementDetailDto:
    return context.services.requirement_service.detail(context.principal, requirement_id)


@router.get("/requirements/{requirement_id}/versions", response_model=list[RequirementVersionDto])
def list_versions(
    requirement_id: uuid.UUID, context: RequestContext = Depends(ctx)
) -> list[RequirementVersionDto]:
    return context.services.requirement_service.versions(context.principal, requirement_id)
