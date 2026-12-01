"""Controlled deletion (FR-042)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import JSONResponse

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import (
    ApproveDeletionRequest,
    CreateDeletionRequest,
    CreateEmergencyAccessRequest,
    DeletionRequestDto,
    EmergencyAccessDecisionRequest,
    EmergencyAccessDto,
    EmergencyAccessExecuteResponse,
    ExecuteDeletionRequest,
    ExecuteEmergencyAccessRequest,
    RejectDeletionRequest,
)
from roster_agent.domain.errors import DomainError

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/deletions", status_code=status.HTTP_201_CREATED, response_model=DeletionRequestDto)
def create_deletion_request(
    payload: CreateDeletionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> DeletionRequestDto:
    if not idempotency_key:
        raise DomainError(
            "Idempotency-Key header is required for deletion requests",
            details={"code": "INVALID_ARGUMENT"},
        )
    return context.services.retention.create(
        context.principal,
        payload,
        idempotency_key=idempotency_key,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )


@router.get("/deletions/{request_id}", response_model=DeletionRequestDto)
def get_deletion_request(request_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> DeletionRequestDto:
    return context.services.retention.get(context.principal, request_id)


@router.post("/deletions/{request_id}/approve", response_model=DeletionRequestDto)
def approve_deletion(
    request_id: uuid.UUID,
    payload: ApproveDeletionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> DeletionRequestDto:
    return context.services.retention.approve(
        context.principal,
        request_id,
        payload,
        source_ip=request.client.host if request.client else None,
    )


@router.post("/deletions/{request_id}/reject", response_model=DeletionRequestDto)
def reject_deletion(
    request_id: uuid.UUID,
    payload: RejectDeletionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> DeletionRequestDto:
    return context.services.retention.reject(
        context.principal,
        request_id,
        payload,
        source_ip=request.client.host if request.client else None,
    )


@router.post(
    "/deletions/{request_id}/execute",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DeletionRequestDto,
)
def execute_deletion(
    request_id: uuid.UUID,
    payload: ExecuteDeletionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> DeletionRequestDto:
    return context.services.retention.execute(
        context.principal,
        request_id,
        payload,
        source_ip=request.client.host if request.client else None,
    )


# ---------------------------------------------------------------------------
# Emergency access (T159)
# ---------------------------------------------------------------------------
@router.post(
    "/emergency-access-requests",
    status_code=status.HTTP_201_CREATED,
    response_model=EmergencyAccessDto,
)
def create_emergency_access_request(
    payload: CreateEmergencyAccessRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> EmergencyAccessDto:
    if not idempotency_key:
        raise DomainError(
            "Idempotency-Key header is required for emergency access requests",
            details={"code": "INVALID_ARGUMENT"},
        )
    return context.services.emergency_access.create(
        context.principal,
        payload,
        idempotency_key=idempotency_key,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )


@router.get(
    "/emergency-access-requests/{request_id}",
    response_model=EmergencyAccessDto,
)
def get_emergency_access_request(
    request_id: uuid.UUID, context: RequestContext = Depends(ctx)
) -> EmergencyAccessDto:
    return context.services.emergency_access.get(context.principal, request_id)


@router.post(
    "/emergency-access-requests/{request_id}/approve",
    response_model=EmergencyAccessDto,
)
def approve_emergency_access_request(
    request_id: uuid.UUID,
    payload: EmergencyAccessDecisionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> EmergencyAccessDto:
    return context.services.emergency_access.approve(
        context.principal,
        request_id,
        payload,
        request_id_header=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )


@router.post(
    "/emergency-access-requests/{request_id}/reject",
    response_model=EmergencyAccessDto,
)
def reject_emergency_access_request(
    request_id: uuid.UUID,
    payload: EmergencyAccessDecisionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> EmergencyAccessDto:
    return context.services.emergency_access.reject(
        context.principal,
        request_id,
        payload,
        request_id_header=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )


@router.post(
    "/emergency-access-requests/{request_id}/execute",
    response_model=EmergencyAccessExecuteResponse,
)
def execute_emergency_access_request(
    request_id: uuid.UUID,
    payload: ExecuteEmergencyAccessRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
):
    result = context.services.emergency_access.execute(
        context.principal,
        request_id,
        payload,
        request_id_header=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
    if not result.ok:
        return JSONResponse(
            status_code=result.http_status,
            content={
                "code": result.error_code,
                "message": "Emergency access could not be completed",
                "request": result.response.request.model_dump(mode="json"),
            },
        )
    return result.response
