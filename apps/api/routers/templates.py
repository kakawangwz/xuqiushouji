"""Published question templates (MVP has exactly one)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.api_models import TemplateSummary

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=list[TemplateSummary])
def list_templates(context: RequestContext = Depends(ctx)) -> list[TemplateSummary]:
    rows = context.services.references.list_templates()
    result = []
    for row in rows:
        dimensions = [
            dimension.get("dimension_code") for dimension in (row.content_json or {}).get("dimensions", [])
        ]
        result.append(
            TemplateSummary(
                template_code=row.template_code,
                version=row.version,
                published_at=row.published_at,
                dimensions=[str(item) for item in dimensions],
            )
        )
    return result
