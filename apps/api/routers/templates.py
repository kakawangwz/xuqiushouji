"""Published question templates (MVP has exactly one)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from apps.api.dependencies import RequestContext, ctx
from roster_agent.application.dto.api_models import TemplateSummary

router = APIRouter(prefix="/templates", tags=["templates"])


def _dimension_codes(content: dict) -> list[str]:
    """Return each dimension once, preserving the template's first-seen order.

    The 2.0.0 script groups questions into interview phases, so the same
    dimension code can appear in several groups; the summary must stay a
    dimension list, not a phase list.
    """
    codes: dict[str, None] = {}
    for dimension in content.get("dimensions", []):
        code = dimension.get("dimension_code")
        if code:
            codes.setdefault(str(code), None)
    return list(codes)


@router.get("", response_model=list[TemplateSummary])
def list_templates(context: RequestContext = Depends(ctx)) -> list[TemplateSummary]:
    rows = context.services.references.list_templates()
    result = []
    for row in rows:
        result.append(
            TemplateSummary(
                template_code=row.template_code,
                version=row.version,
                published_at=row.published_at,
                dimensions=_dimension_codes(row.content_json or {}),
            )
        )
    return result
