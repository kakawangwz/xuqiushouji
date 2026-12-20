"""Local/test-only report creation endpoint for the read-only web harness."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Request, status

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import CreateReportRequest, ReportRequestResponse
from roster_agent.domain.errors import DomainError

router = APIRouter(tags=["reports-dev"])


@router.post(
    "/sessions/{session_id}/reports",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ReportRequestResponse,
)
def create_report(
    session_id: uuid.UUID,
    payload: CreateReportRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ReportRequestResponse:
    if not idempotency_key:
        raise DomainError(
            "Idempotency-Key header is required for report requests",
            details={"code": "INVALID_ARGUMENT"},
        )
    return context.services.report_service.request(
        context.principal,
        session_id,
        report_type=payload.report_type,
        requested_after_input_seq=payload.requested_after_input_seq,
        idempotency_key=idempotency_key,
        request_id=request_id_of(request),
    )
