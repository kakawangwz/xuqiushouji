"""Snapshot report read endpoints (US6)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request

from apps.api.dependencies import RequestContext, ctx, request_id_of
from roster_agent.application.dto.api_models import (
    ReportDetail,
    ReportMarkdownResponse,
    ReportRequestResponse,
    ReportSummary,
)

router = APIRouter(tags=["reports"])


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
