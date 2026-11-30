"""Build the per-turn model context (SC-009 budget).

Rules:
  * 10--20 recent turns, oldest first;
  * confirmed requirements and their field values come before unconfirmed ones;
  * ledger summaries are *navigation aids only* -- they can never be used as
    evidence (constitution I);
  * the rendered context is capped to stay well under the 12k-token budget.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from roster_agent.infrastructure.db.models.requirement import (
    Requirement,
    RequirementFieldValue,
    RequirementVersion,
)
from roster_agent.infrastructure.db.repositories.message_repository import MessageRepository
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository

MAX_CONTEXT_CHARS = 24_000  # ~12k tokens for Chinese text
MAX_LEDGER_ITEMS = 60


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    display_no: str
    requirement_type: str
    status: str
    authority_status: str
    title: str
    fields: tuple[str, ...] = ()


@dataclass(slots=True)
class ContextBundle:
    recent_turns: list[tuple[str, str]] = field(default_factory=list)
    confirmed: list[LedgerEntry] = field(default_factory=list)
    open_items: list[LedgerEntry] = field(default_factory=list)
    open_ambiguities: list[str] = field(default_factory=list)
    next_question: str | None = None
    session_status: str = ""
    scenario_type: str = ""
    scope: dict = field(default_factory=dict)

    def render(self) -> str:
        lines: list[str] = []
        lines.append(f"会话状态：{self.session_status}；场景：{self.scenario_type}")
        if self.scope:
            lines.append(f"已声明范围：{self.scope}")
        if self.next_question:
            lines.append(f"本轮原本想追问：{self.next_question}")
        if self.confirmed:
            lines.append("")
            lines.append("已确认需求（最高可信度，仅作上下文）：")
            for entry in self.confirmed:
                lines.append(
                    f"- {entry.display_no} [{entry.requirement_type}/{entry.status}/{entry.authority_status}] {entry.title}"
                )
        if self.open_items:
            lines.append("")
            lines.append("待处理需求（需要继续澄清或确认）：")
            for entry in self.open_items:
                fields = "，".join(entry.fields[:8])
                lines.append(
                    f"- {entry.display_no} [{entry.requirement_type}/{entry.status}/{entry.authority_status}] "
                    f"{entry.title}" + (f"（字段：{fields}）" if fields else "")
                )
        if self.open_ambiguities:
            lines.append("")
            lines.append("未解决的歧义：")
            for item in self.open_ambiguities[:20]:
                lines.append(f"- {item}")
        lines.append("")
        lines.append("最近对话：")
        for sender, text in self.recent_turns:
            lines.append(f"{sender}: {text}")
        rendered = "\n".join(lines)
        if len(rendered) > MAX_CONTEXT_CHARS:
            rendered = rendered[-MAX_CONTEXT_CHARS:]
        return rendered


class ContextBuilder:
    def __init__(
        self,
        *,
        sessions: SessionRepository,
        messages: MessageRepository,
        requirements: RequirementRepository,
        recent_turns: int = 20,
    ) -> None:
        self.sessions = sessions
        self.messages = messages
        self.requirements = requirements
        self.recent_turns = max(10, min(20, recent_turns))

    def build(
        self,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        next_question: str | None = None,
    ) -> ContextBundle:
        session = self.sessions.get(tenant_id, session_id)
        if session is None:
            return ContextBundle()
        turns = self.messages.recent_turns(tenant_id, session_id, limit=self.recent_turns)
        confirmed: list[LedgerEntry] = []
        open_items: list[LedgerEntry] = []
        ambiguities: list[str] = []
        for requirement in self.requirements.list_for_session(tenant_id, session_id):
            version: RequirementVersion | None = self.requirements.current_version(tenant_id, requirement.id)
            if version is None:
                continue
            values = self.requirements.field_values(tenant_id, requirement.id, version.version_no)
            entry = self._entry(requirement, version, values)
            if requirement.status == "CONFIRMED":
                confirmed.append(entry)
            elif requirement.status not in {"WITHDRAWN", "SKIPPED", "NOT_APPLICABLE"}:
                open_items.append(entry)
            ambiguities.extend(
                f"{requirement.display_no} {value.field_code}"
                for value in values
                if value.field_status == "TO_CLARIFY"
            )
        return ContextBundle(
            recent_turns=[(m.sender_type, m.content_redacted) for m in turns],
            confirmed=confirmed[:MAX_LEDGER_ITEMS],
            open_items=open_items[:MAX_LEDGER_ITEMS],
            open_ambiguities=ambiguities,
            next_question=next_question,
            session_status=session.status,
            scenario_type=session.scenario_type,
            scope=session.scope_json or {},
        )

    @staticmethod
    def _entry(
        requirement: Requirement,
        version: RequirementVersion,
        values: list[RequirementFieldValue],
    ) -> LedgerEntry:
        return LedgerEntry(
            display_no=requirement.display_no,
            requirement_type=requirement.requirement_type,
            status=requirement.status,
            authority_status=requirement.authority_status,
            title=version.title,
            fields=tuple(f"{value.field_code}={value.normalized_value_json}" for value in values),
        )
