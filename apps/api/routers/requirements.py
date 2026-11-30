"""Requirement ledger endpoints (US1/US2)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import (
    AuthorityVerificationDto,
    AuthorityVerificationRequest,
    ConfirmRequirementRequest,
    PatchRequirementRequest,
    RequirementDetailDto,
    RequirementListResponse,
    RequirementVersionDto,
    StatusCommandRequest,
    WithdrawRequirementRequest,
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


@router.patch("/requirements/{requirement_id}", response_model=RequirementDetailDto)
def patch_requirement(
    requirement_id: uuid.UUID,
    payload: PatchRequirementRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> RequirementDetailDto:
    context.services.requirement_service.update(
        context.principal,
        requirement_id,
        payload,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
    return context.services.requirement_service.detail(context.principal, requirement_id)


@router.post("/requirements/{requirement_id}/confirm", response_model=RequirementDetailDto)
def confirm_requirement(
    requirement_id: uuid.UUID,
    payload: ConfirmRequirementRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> RequirementDetailDto:
    context.services.requirement_service.confirm(
        context.principal,
        requirement_id,
        payload,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
    return context.services.requirement_service.detail(context.principal, requirement_id)


@router.post("/requirements/{requirement_id}/withdraw", response_model=RequirementDetailDto)
def withdraw_requirement(
    requirement_id: uuid.UUID,
    payload: WithdrawRequirementRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> RequirementDetailDto:
    context.services.requirement_service.withdraw(
        context.principal,
        requirement_id,
        payload,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
    return context.services.requirement_service.detail(context.principal, requirement_id)


@router.post("/requirements/{requirement_id}/status", response_model=RequirementDetailDto)
def status_command(
    requirement_id: uuid.UUID,
    payload: StatusCommandRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> RequirementDetailDto:
    context.services.requirement_service.status_command(
        context.principal,
        requirement_id,
        payload,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
    return context.services.requirement_service.detail(context.principal, requirement_id)


@router.post(
    "/requirements/{requirement_id}/authority-verifications",
    status_code=status.HTTP_201_CREATED,
    response_model=AuthorityVerificationDto,
)
def add_authority_verification(
    requirement_id: uuid.UUID,
    payload: AuthorityVerificationRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> AuthorityVerificationDto:
    row = context.services.authority.verify(
        context.principal,
        requirement_id,
        payload,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
    return AuthorityVerificationDto(
        verification_id=str(row.id),
        requirement_id=str(row.requirement_id),
        version_no=row.version_no,
        verifier_user_id=str(row.verifier_user_id),
        verifier_role=row.verifier_role,
        source_reference=row.source_reference_json,
        scope=row.scope_json,
        effective_from=row.effective_from,
        effective_to=row.effective_to,
        verification_result=row.verification_result,  # type: ignore[arg-type]
        note=row.note,
        created_at=row.created_at,
    )


@router.get("/requirements/{requirement_id}/versions", response_model=list[RequirementVersionDto])
def list_versions(
    requirement_id: uuid.UUID, context: RequestContext = Depends(ctx)
) -> list[RequirementVersionDto]:
    return context.services.requirement_service.versions(context.principal, requirement_id)
