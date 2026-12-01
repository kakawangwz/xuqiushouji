"""Snapshot report endpoints (US6)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Request, status

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import (
    CreateReportRequest,
    ReportDetail,
    ReportMarkdownResponse,
    ReportRequestResponse,
    ReportSummary,
)
from roster_agent.domain.errors import DomainError

router = APIRouter(tags=["reports"])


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


@router.get("/sessions/{session_id}/reports", response_model=list[ReportSummary])
def list_reports(session_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> list[ReportSummary]:
    return context.services.report_service.list_versions(context.principal, session_id)


@router.get("/report-requests/{report_request_id}", response_model=ReportRequestResponse)
def get_report_request(
    report_request_id: uuid.UUID, context: RequestContext = Depends(ctx)
) -> ReportRequestResponse:
    return context.services.report_service.get_request(context.principal, report_request_id)


@router.get("/reports/{report_id}", response_model=ReportDetail)
def get_report(report_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> ReportDetail:
    return context.services.report_service.get(context.principal, report_id)


@router.get("/reports/{report_id}/markdown", response_model=ReportMarkdownResponse)
def get_report_markdown(
    report_id: uuid.UUID,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> ReportMarkdownResponse:
    return context.services.report_service.markdown(
        context.principal,
        report_id,
        request_id=request_id_of(request),
        source_ip=request.client.host if request.client else None,
    )
