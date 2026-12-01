"""Extraction coverage v2 (non-numeric pain points/goals and exclusions).

This suite is separate from frozen v1; v1 remains the SC-004/SC-005 gate.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roster_agent.application.services.analysis_pipeline import CommandKind, run_pipeline
from roster_agent.infrastructure.llm.providers.mock import build_proposal

pytestmark = pytest.mark.eval

EVAL_DIR = Path(__file__).resolve().parent / "extraction_v2"
CASES = json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8"))["cases"]


def _pipeline(case: dict):
    return run_pipeline(build_proposal(case["message"]), message_text=case["message"])


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_extraction_v2_case(case: dict) -> None:
    pipeline = _pipeline(case)
    assert pipeline.proposal.primary_intent.value == case["primary_intent"], case["id"]

    predicted = {
        (field.field_code, str(field.normalized_value)): field for field in pipeline.fields
    }
    for expected in case["expected_fields"]:
        key = (expected["field_code"], str(expected["normalized_value"]))
        assert key in predicted, f"{case['id']} missing {key}"
        field = predicted[key]
        if "dimension" in expected:
            assert field.dimension == expected["dimension"]
        for scope_key, scope_value in expected.get("scope", {}).items():
            assert field.scope.get(scope_key) == scope_value
        if "field_status" in expected:
            assert field.field_status.value == expected["field_status"]

    predicted_codes = {field.field_code for field in pipeline.fields}
    for forbidden in case.get("forbidden_field_codes", []):
        assert forbidden not in predicted_codes, f"{case['id']} unexpectedly captured {forbidden}"

    if case.get("forbid_confirmation"):
        assert not any(
            command.kind is CommandKind.SUGGEST_CONFIRMATION for command in pipeline.commands
        )
