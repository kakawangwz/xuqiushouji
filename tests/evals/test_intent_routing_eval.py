"""Route-intent coverage (intent_routing_v1) for the deterministic Mock Provider."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roster_agent.application.services.analysis_pipeline import CommandKind, run_pipeline
from roster_agent.infrastructure.llm.providers.mock import build_proposal

pytestmark = pytest.mark.eval

EVAL_DIR = Path(__file__).resolve().parent / "intent_routing_v1"
CASES = json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_intent_routing_case(case: dict) -> None:
    message = case["message"]
    pipeline = run_pipeline(build_proposal(message), message_text=message)

    assert pipeline.proposal.primary_intent.value == case["primary_intent"], case["id"]
    for intent in case.get("secondary_intents", []):
        assert intent in {item.value for item in pipeline.proposal.all_intents()}
    if case.get("confirmation_decision"):
        assert pipeline.proposal.confirmation_decision is not None
        assert pipeline.proposal.confirmation_decision.value == case["confirmation_decision"]

    predicted = {(field.field_code, str(field.normalized_value)) for field in pipeline.fields}
    for expected in case.get("expected_fields", []):
        assert (expected["field_code"], str(expected["normalized_value"])) in predicted

    captures = [command for command in pipeline.commands if command.kind is CommandKind.CAPTURE_FIELDS]
    assert bool(captures) is bool(case["expect_capture"]), case["id"]

    expected_command = case.get("expected_command")
    kinds = {command.kind.value for command in pipeline.commands}
    if expected_command is None:
        assert CommandKind.CAPTURE_FIELDS.value not in kinds or not case["expect_capture"]
    else:
        assert expected_command in kinds, case["id"]
