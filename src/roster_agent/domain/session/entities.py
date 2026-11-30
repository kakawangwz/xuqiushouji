"""Pure session value objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from roster_agent.domain.enums import ScenarioType, SessionStatus


@dataclass(slots=True, frozen=True)
class SessionScope:
    """Declared scope.  Codes are opaque hospital dictionary keys."""

    org_unit_codes: tuple[str, ...] = ()
    org_unit_labels: tuple[str, ...] = ()
    campus_codes: tuple[str, ...] = ()
    department_codes: tuple[str, ...] = ()

    @classmethod
    def from_json(cls, raw: dict[str, Any] | None) -> SessionScope:
        raw = raw or {}
        return cls(
            org_unit_codes=tuple(raw.get("org_unit_codes", ()) or ()),
            org_unit_labels=tuple(raw.get("org_unit_labels", ()) or ()),
            campus_codes=tuple(raw.get("campus_codes", ()) or ()),
            department_codes=tuple(raw.get("department_codes", ()) or ()),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "org_unit_codes": list(self.org_unit_codes),
            "org_unit_labels": list(self.org_unit_labels),
            "campus_codes": list(self.campus_codes),
            "department_codes": list(self.department_codes),
        }


@dataclass(slots=True)
class SessionSnapshot:
    session_id: str
    tenant_id: str
    status: SessionStatus
    scenario_type: ScenarioType
    revision: int
    question_plan_revision: int
    next_input_seq: int
    next_process_input_seq: int
    next_message_order: int
    next_event_seq: int
    template_code: str
    template_version: str
    scope: SessionScope = field(default_factory=SessionScope)
    created_by: str = ""
    title: str = ""
    updated_at: datetime | None = None
    closed_at: datetime | None = None
