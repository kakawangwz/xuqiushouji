"""Session lifecycle, controls, restore (US1/US4/US7)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, status

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import (
    CreateSessionRequest,
    PatchSessionRequest,
    SessionControlRequest,
    SessionCreatedResponse,
    SessionDetail,
    SessionListResponse,
)
from roster_agent.application.dto.session_restore import SessionRestoreResponse

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _idempotency_key(header_value: str | None) -> str:
    return header_value or str(uuid.uuid4())


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SessionCreatedResponse)
def create_session(
    payload: CreateSessionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> SessionCreatedResponse:
    return context.services.session_service.create(
        context.principal,
        title=payload.title,
        template_code=payload.template_code,
        scenario_type=payload.scenario_type,
        declared_business_role=payload.declared_business_role,
        scope=payload.scope.model_dump(),
        idempotency_key=_idempotency_key(idempotency_key),
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )


@router.get("", response_model=SessionListResponse)
def list_sessions(
    context: RequestContext = Depends(ctx),
    cursor: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100),
) -> SessionListResponse:
    return context.services.session_service.list(context.principal, cursor=cursor, limit=limit)


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(session_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> SessionDetail:
    return context.services.session_service.detail(context.principal, session_id)


@router.patch("/{session_id}", response_model=SessionDetail)
def patch_session(
    session_id: uuid.UUID,
    payload: PatchSessionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> SessionDetail:
    return context.services.session_service.patch(
        context.principal,
        session_id,
        payload,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )


@router.post("/{session_id}/controls", response_model=SessionDetail)
def control_session(
    session_id: uuid.UUID,
    payload: SessionControlRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> SessionDetail:
    return context.services.session_service.control(
        context.principal,
        session_id,
        payload,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )


@router.get("/{session_id}/restore", response_model=SessionRestoreResponse)
def restore_session(session_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> SessionRestoreResponse:
    return context.services.session_service.restore(context.principal, session_id)
