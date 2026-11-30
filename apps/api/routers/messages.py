"""Message intake, listing and recovery (US1, FR-006)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, status

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import (
    MessageAcceptedResponse,
    MessageDto,
    MessageListResponse,
    SendMessageRequest,
)
from roster_agent.domain.errors import DomainError

router = APIRouter(tags=["messages"])


@router.post(
    "/sessions/{session_id}/messages",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MessageAcceptedResponse,
)
def send_message(
    session_id: uuid.UUID,
    payload: SendMessageRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> MessageAcceptedResponse:
    if not idempotency_key:
        raise DomainError(
            "Idempotency-Key header is required for messages",
            details={"code": "INVALID_ARGUMENT"},
        )
    accepted, _created = context.services.message_service.send(
        context.principal,
        session_id,
        content=payload.content,
        idempotency_key=idempotency_key,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
    return accepted


@router.get("/sessions/{session_id}/messages", response_model=MessageListResponse)
def list_messages(
    session_id: uuid.UUID,
    context: RequestContext = Depends(ctx),
    cursor: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100),
) -> MessageListResponse:
    return context.services.message_service.list(context.principal, session_id, cursor=cursor, limit=limit)


@router.get("/messages/{message_id}", response_model=MessageDto)
def get_message(message_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> MessageDto:
    return context.services.message_service.get(context.principal, message_id)


@router.post(
    "/messages/{message_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MessageDto,
)
def retry_message(message_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> MessageDto:
    return context.services.message_service.retry(context.principal, message_id)


@router.post("/messages/{message_id}/skip-processing", response_model=MessageDto)
def skip_processing(message_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> MessageDto:
    return context.services.message_service.skip_processing(context.principal, message_id)
