"""Right-panel analysis, corrections and feedback (US3)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, status

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.analysis_dto import (
    AnalysisResponse,
    CorrectionRequest,
    CorrectionResponse,
)
from roster_agent.application.dto.api_models import AnalysisFeedbackRequest

router = APIRouter(tags=["analyses"])


@router.get("/messages/{message_id}/analysis", response_model=AnalysisResponse)
def get_analysis(message_id: uuid.UUID, context: RequestContext = Depends(ctx)) -> AnalysisResponse:
    return context.services.analysis_query.get(context.principal, message_id)


@router.post(
    "/analyses/{analysis_id}/corrections",
    status_code=status.HTTP_201_CREATED,
    response_model=CorrectionResponse,
)
def correct_field(
    analysis_id: uuid.UUID,
    payload: CorrectionRequest,
    request: Request,
    context: RequestContext = Depends(ctx),
) -> CorrectionResponse:
    return context.services.analysis_correction.correct(
        context.principal,
        analysis_id,
        payload,
        source_ip=request.client.host if request.client else None,
    )


@router.post("/analyses/{analysis_id}/feedback", status_code=status.HTTP_201_CREATED)
def add_feedback(
    analysis_id: uuid.UUID,
    payload: AnalysisFeedbackRequest,
    context: RequestContext = Depends(ctx),
) -> dict[str, Any]:
    return context.services.analysis_feedback.add(context.principal, analysis_id, payload)
