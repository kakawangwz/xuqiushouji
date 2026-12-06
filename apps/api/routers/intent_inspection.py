"""Read-only right-panel intent inspection endpoint."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.intent_analysis_dto import IntentAnalysisResponse

router = APIRouter(tags=["intent-inspection"])


@router.get("/messages/{message_id}/analysis", response_model=IntentAnalysisResponse)
def get_intent_analysis(
    message_id: uuid.UUID, context: RequestContext = Depends(ctx)
) -> IntentAnalysisResponse:
    return context.services.intent_inspection.get(context.principal, message_id)
