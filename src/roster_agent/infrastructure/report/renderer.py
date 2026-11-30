"""Render a :class:`ReportDocument` to Markdown with the frozen Jinja2 template.

Jinja2 lives in infrastructure so the domain stays dependency-free; the template
is Git-managed and versioned with the report schema.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from roster_agent.domain.report.builder import (
    AUTHORITY_LABELS_ZH,
    PRIORITY_STATUS_LABELS_ZH,
    REPORT_STATUS_ORDER,
    STATUS_LABELS_ZH,
    TYPE_LABELS_ZH,
    ReportDocument,
)

DEFAULT_TEMPLATE_DIR = Path(__file__).resolve().parents[4] / "templates" / "reports"


class ReportRenderer:
    def __init__(self, template_dir: Path | None = None, template_name: str = "report.md.j2") -> None:
        directory = template_dir or DEFAULT_TEMPLATE_DIR
        self.environment = Environment(
            loader=FileSystemLoader(str(directory)),
            autoescape=select_autoescape(enabled_extensions=(), default=False),
            trim_blocks=True,
            lstrip_blocks=True,
            undefined=StrictUndefined,
        )
        self.template = self.environment.get_template(template_name)

    def render(self, document: ReportDocument, *, labels: dict[str, Any] | None = None) -> str:
        context = {
            "document": document,
            "sections": document.sections,
            "unresolved": document.unresolved,
            "status_order": [s.value for s in REPORT_STATUS_ORDER],
            "status_labels": {s.value: label for s, label in STATUS_LABELS_ZH.items()},
            "type_labels": {t.value: label for t, label in TYPE_LABELS_ZH.items()},
            "authority_labels": {a.value: label for a, label in AUTHORITY_LABELS_ZH.items()},
            "priority_labels": {p.value: label for p, label in PRIORITY_STATUS_LABELS_ZH.items()},
        }
        if labels:
            context.update(labels)
        return self.template.render(**context).strip() + "\n"
