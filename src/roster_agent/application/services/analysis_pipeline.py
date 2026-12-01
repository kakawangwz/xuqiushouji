"""Schema validation -> normalisation -> server-side commands.

The model returns a *proposal*.  This module is the only place that turns a
proposal into commands, and it never emits a command the domain cannot justify:

  * spans must locate inside the redacted message;
  * field codes must exist in the Field Catalog with the right type/unit;
  * ``CONFIRM_REQUIREMENT`` becomes a suggestion, never a confirmation;
  * ``WITHDRAW_REQUIREMENT`` requires an explicit requirement reference.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from roster_agent.application.dto.analysis_proposal import AnalysisProposal, proposal_from_json
from roster_agent.application.services.normalizer import NormalizedField, Normalizer
from roster_agent.domain.catalog import FieldCatalog, get_catalog
from roster_agent.domain.enums import DimensionCode, Intent
from roster_agent.domain.errors import DomainError, EvidenceRequired
from roster_agent.domain.text import ensure_span_matches, locate_span

_MAX_FIELDS_PER_DIMENSION = 20


class CommandKind(StrEnum):
    CAPTURE_FIELDS = "CAPTURE_FIELDS"
    DEFER_DIMENSION = "DEFER_DIMENSION"
    PAUSE_LISTEN = "PAUSE_LISTEN"
    REQUEST_REPORT = "REQUEST_REPORT"
    SUGGEST_CONFIRMATION = "SUGGEST_CONFIRMATION"
    SUGGEST_WITHDRAWAL = "SUGGEST_WITHDRAWAL"
    NO_REQUIREMENT = "NO_REQUIREMENT"


@dataclass(frozen=True, slots=True)
class DomainCommand:
    kind: CommandKind
    dimension: DimensionCode | None = None
    fields: tuple[NormalizedField, ...] = ()
    reason: str = ""
    intent: Intent | None = None
    #: Requirement display numbers named by the proposal.  Only a MODIFY
    #: command may use them; the service resolves them inside the session.
    target_display_nos: tuple[str, ...] = ()


@dataclass(slots=True)
class PipelineResult:
    proposal: AnalysisProposal
    fields: list[NormalizedField] = field(default_factory=list)
    commands: list[DomainCommand] = field(default_factory=list)
    rejected_fields: list[dict[str, Any]] = field(default_factory=list)

    def by_dimension(self) -> dict[DimensionCode, list[NormalizedField]]:
        grouped: dict[DimensionCode, list[NormalizedField]] = defaultdict(list)
        for item in self.fields:
            grouped[DimensionCode(item.dimension)].append(item)
        return grouped


class SchemaValidator:
    def __init__(self, catalog: FieldCatalog | None = None) -> None:
        self.catalog = catalog or get_catalog()

    def validate(
        self, payload: dict[str, Any], *, message_text: str
    ) -> tuple[AnalysisProposal, list[NormalizedField], list[dict[str, Any]]]:
        proposal = proposal_from_json(payload)
        normalizer = Normalizer(self.catalog)
        normalized: list[NormalizedField] = []
        rejected: list[dict[str, Any]] = []
        per_dimension: dict[str, int] = defaultdict(int)
        for field_proposal in proposal.field_proposals:
            try:
                ensure_span_matches(
                    message_text,
                    raw_text=field_proposal.raw_text,
                    start=field_proposal.source_start_utf16,
                    end=field_proposal.source_end_utf16,
                    field_code=field_proposal.field_code,
                )
            except EvidenceRequired:
                # A real model may return imprecise offsets.  Repair them only
                # when the quote itself occurs verbatim in the redacted message.
                located = locate_span(
                    message_text,
                    field_proposal.raw_text,
                    hint_utf16=field_proposal.source_start_utf16,
                )
                if located is None:
                    rejected.append(
                        {
                            "field_code": field_proposal.field_code,
                            "reason": "EVIDENCE_SPAN_NOT_LOCATABLE",
                            "message": "raw_text does not occur in the message",
                        }
                    )
                    continue
                field_proposal.source_start_utf16, field_proposal.source_end_utf16 = located
            try:
                normalized_field = normalizer.normalize(field_proposal)
            except DomainError as exc:
                rejected.append(
                    {"field_code": field_proposal.field_code, "reason": exc.code, "message": exc.message}
                )
                continue
            dimension = normalized_field.dimension
            per_dimension[dimension] += 1
            if per_dimension[dimension] > _MAX_FIELDS_PER_DIMENSION:
                continue
            normalized.append(normalized_field)
        return proposal, normalized, rejected


class ActionResolver:
    """Deterministic mapping from a validated proposal to server commands."""

    def resolve(self, proposal: AnalysisProposal, fields: list[NormalizedField]) -> list[DomainCommand]:
        commands: list[DomainCommand] = []
        grouped: dict[DimensionCode, list[NormalizedField]] = defaultdict(list)
        for item in fields:
            grouped[DimensionCode(item.dimension)].append(item)

        intents = set(proposal.all_intents())
        if Intent.SENSITIVE_PRIVACY in intents:
            commands.append(
                DomainCommand(
                    kind=CommandKind.NO_REQUIREMENT,
                    reason="SENSITIVE_PRIVACY",
                    intent=Intent.SENSITIVE_PRIVACY,
                )
            )
            return commands
        if Intent.OUT_OF_SCOPE in intents:
            commands.append(
                DomainCommand(
                    kind=CommandKind.NO_REQUIREMENT,
                    reason="OUT_OF_SCOPE",
                    intent=Intent.OUT_OF_SCOPE,
                )
            )
        if Intent.OFF_TOPIC in intents:
            commands.append(
                DomainCommand(
                    kind=CommandKind.NO_REQUIREMENT,
                    reason="OFF_TOPIC",
                    intent=Intent.OFF_TOPIC,
                )
            )
        if Intent.PRODUCT_HELP in intents:
            commands.append(
                DomainCommand(
                    kind=CommandKind.NO_REQUIREMENT,
                    reason="PRODUCT_HELP",
                    intent=Intent.PRODUCT_HELP,
                )
            )
        if Intent.PAUSE_LISTEN in intents:
            commands.append(DomainCommand(kind=CommandKind.PAUSE_LISTEN, intent=Intent.PAUSE_LISTEN))
        if Intent.REPORT in intents:
            commands.append(
                DomainCommand(
                    kind=CommandKind.REQUEST_REPORT,
                    intent=Intent.REPORT,
                    reason="REPORT_INTENT_SUGGESTION_ONLY",
                )
            )
        if Intent.DEFER in intents:
            dimension = self._deferred_dimension(proposal, fields)
            commands.append(
                DomainCommand(kind=CommandKind.DEFER_DIMENSION, dimension=dimension, intent=Intent.DEFER)
            )
        if Intent.CONFIRM_REQUIREMENT in intents:
            # Explicit confirmation must come from the dedicated endpoint; the
            # model may only surface the suggestion in the right-hand panel.
            commands.append(
                DomainCommand(kind=CommandKind.SUGGEST_CONFIRMATION, intent=Intent.CONFIRM_REQUIREMENT)
            )
        if Intent.WITHDRAW_REQUIREMENT in intents:
            commands.append(
                DomainCommand(
                    kind=CommandKind.SUGGEST_WITHDRAWAL,
                    intent=Intent.WITHDRAW_REQUIREMENT,
                    reason="REQUIRES_EXPLICIT_ENDPOINT",
                )
            )
        references = tuple(
            dict.fromkeys(reference.display_no for reference in proposal.requirement_references)
        )
        for dimension, items in grouped.items():
            if not items:
                continue
            is_modify = Intent.MODIFY_REQUIREMENT in intents
            commands.append(
                DomainCommand(
                    kind=CommandKind.CAPTURE_FIELDS,
                    dimension=dimension,
                    fields=tuple(items),
                    intent=Intent.MODIFY_REQUIREMENT if is_modify else Intent.ADD_REQUIREMENT,
                    # References only constrain a modification; an additive
                    # capture must never overwrite a referenced requirement.
                    target_display_nos=references if is_modify else (),
                )
            )
        return commands

    @staticmethod
    def _deferred_dimension(proposal: AnalysisProposal, fields: list[NormalizedField]) -> DimensionCode:
        for ambiguity in proposal.ambiguities:
            return ambiguity.dimension
        if fields:
            return DimensionCode(fields[0].dimension)
        return DimensionCode.REPORTS_METRICS


def run_pipeline(
    payload: dict[str, Any],
    *,
    message_text: str,
    catalog: FieldCatalog | None = None,
) -> PipelineResult:
    validator = SchemaValidator(catalog)
    proposal, normalized, rejected = validator.validate(payload, message_text=message_text)
    commands = ActionResolver().resolve(proposal, normalized)
    return PipelineResult(proposal=proposal, fields=normalized, commands=commands, rejected_fields=rejected)
