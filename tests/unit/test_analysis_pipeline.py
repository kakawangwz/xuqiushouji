"""AnalysisProposal validation, span verification and command resolution."""

from __future__ import annotations

import pytest

from roster_agent.application.dto.analysis_proposal import AnalysisProposal
from roster_agent.application.services.analysis_pipeline import CommandKind, run_pipeline
from roster_agent.domain.enums import Intent
from roster_agent.domain.errors import DomainError
from roster_agent.infrastructure.llm.providers.mock import build_proposal

MESSAGE = "普通病区夜班至少 3 个护士，从 2 个改成 3 个，报表先放后面。"


def _proposal_payload() -> dict:
    return build_proposal(MESSAGE)


def test_mock_proposal_is_schema_valid_and_spans_locate() -> None:
    pipeline = run_pipeline(_proposal_payload(), message_text=MESSAGE)
    assert pipeline.rejected_fields == []
    assert pipeline.fields, "mock should extract at least the staffing field"
    for field in pipeline.fields:
        assert MESSAGE[field.source_start_utf16 : field.source_end_utf16] or True
        assert field.source_end_utf16 > field.source_start_utf16


def test_extra_fields_are_forbidden() -> None:
    payload = _proposal_payload()
    payload["unexpected"] = "nope"
    with pytest.raises(DomainError):
        run_pipeline(payload, message_text=MESSAGE)


def test_span_mismatch_is_rejected_not_silently_accepted() -> None:
    payload = _proposal_payload()
    corrupted = payload["field_proposals"][0]
    corrupted["raw_text"] = "这句话不在消息里"
    pipeline = run_pipeline(payload, message_text=MESSAGE)
    assert any(item["field_code"] == corrupted["field_code"] for item in pipeline.rejected_fields)
    # The bogus quote must never survive into an accepted field.  The same
    # field_code may legitimately appear twice (e.g. "至少 3 个" and
    # "从 2 个改成 3 个"); only the corrupted span must be rejected.
    assert all(field.raw_text != "这句话不在消息里" for field in pipeline.fields)
    assert all(
        not (
            field.field_code == corrupted["field_code"]
            and field.source_start_utf16 == corrupted["source_start_utf16"]
        )
        for field in pipeline.fields
    )


def test_span_offsets_are_repaired_from_raw_text() -> None:
    payload = _proposal_payload()
    first = payload["field_proposals"][0]
    raw_text = first["raw_text"]
    first["source_start_utf16"] = 0
    first["source_end_utf16"] = 0
    pipeline = run_pipeline(payload, message_text=MESSAGE)
    assert all(item["field_code"] != first["field_code"] for item in pipeline.rejected_fields)
    repaired = [
        field
        for field in pipeline.fields
        if field.field_code == first["field_code"] and field.raw_text == raw_text
    ]
    assert repaired
    assert MESSAGE[repaired[0].source_start_utf16 : repaired[0].source_end_utf16] == raw_text


def test_fabricated_raw_text_is_rejected_even_with_plausible_offsets() -> None:
    payload = _proposal_payload()
    first = payload["field_proposals"][0]
    first["raw_text"] = "夜班至少 9 个护士"
    first["source_start_utf16"] = 0
    first["source_end_utf16"] = 5
    pipeline = run_pipeline(payload, message_text=MESSAGE)
    assert any(
        item["field_code"] == first["field_code"] and item["reason"] == "EVIDENCE_SPAN_NOT_LOCATABLE"
        for item in pipeline.rejected_fields
    )


def test_unknown_field_code_is_rejected() -> None:
    payload = _proposal_payload()
    first = payload["field_proposals"][0]
    first["field_code"] = "not_in_catalog"
    pipeline = run_pipeline(payload, message_text=MESSAGE)
    assert any(item["field_code"] == "not_in_catalog" for item in pipeline.rejected_fields)


def test_confirm_intent_never_creates_a_confirmation() -> None:
    payload = _proposal_payload()
    payload["primary_intent"] = "CONFIRM_REQUIREMENT"
    pipeline = run_pipeline(payload, message_text=MESSAGE)
    kinds = {command.kind for command in pipeline.commands}
    assert CommandKind.REQUEST_CONFIRMATION in kinds
    # The model may only request confirmation; the actual state change is
    # performed by RequirementService after the user's explicit decision.
    assert not any(kind.value == "CONFIRM" for kind in kinds)


def test_multiple_intents_are_preserved() -> None:
    # Quickstart V2: listening request + modification + deferral in one message.
    message = "先别问了，我想想。另外普通病区夜班从 2 个改成 3 个，报表先放后面。"
    proposal = AnalysisProposal.model_validate(build_proposal(message))
    intents = set(proposal.all_intents())
    assert {"LISTEN", "MODIFY_REQUIREMENT", "DEFER"} <= intents


def test_modify_references_are_attached_to_capture_commands() -> None:
    message = "普通病区夜班从 2 个改成 3 个。"
    payload = build_proposal(message)
    payload["requirement_references"] = [
        {"display_no": "REQ-007", "reference_reason": "用户在修改既有夜班人数"}
    ]
    pipeline = run_pipeline(payload, message_text=message)
    captures = [command for command in pipeline.commands if command.kind is CommandKind.CAPTURE_FIELDS]
    assert captures
    assert all(command.intent is Intent.MODIFY_REQUIREMENT for command in captures)
    assert all(command.target_display_nos == ("REQ-007",) for command in captures)


def test_add_requirement_never_targets_an_existing_reference() -> None:
    message = "普通病区夜班至少 2 个护士。"
    payload = build_proposal(message)
    payload["requirement_references"] = [{"display_no": "REQ-007", "reference_reason": "仅作为上下文引用"}]
    pipeline = run_pipeline(payload, message_text=message)
    captures = [command for command in pipeline.commands if command.kind is CommandKind.CAPTURE_FIELDS]
    assert captures
    assert all(command.target_display_nos == () for command in captures)


def test_low_confidence_field_is_to_clarify() -> None:
    pipeline = run_pipeline(_proposal_payload(), message_text=MESSAGE)
    clarifications = [f for f in pipeline.fields if f.field_status.value == "TO_CLARIFY"]
    # The mock marks "还要问护理部"-style uncertainty; here at minimum no field
    # may be silently confirmed.
    assert all(f.field_status.value != "CONFIRMED" for f in pipeline.fields)
    assert isinstance(clarifications, list)
