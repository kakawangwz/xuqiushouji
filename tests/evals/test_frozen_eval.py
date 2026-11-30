"""Frozen LLM evaluation suite (SC-004 / SC-005).

Deterministic Mock Provider run.  A real-provider acceptance split must be
frozen separately before the pilot; SC-006 conflict regression is the frozen
``high_risk_v1`` set exercised by ``tests/unit/test_conflict_rules.py`` in the
same gate.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roster_agent.application.services.analysis_pipeline import run_pipeline
from roster_agent.domain.catalog import CRITICAL_FIELD_CODES
from roster_agent.infrastructure.llm.providers.mock import build_proposal

pytestmark = pytest.mark.eval

EVAL_DIR = Path(__file__).resolve().parent / "frozen_v1"
_DATA = json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8"))
CASES = _DATA["cases"]
CONFLICT_FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "conflicts" / "high_risk_v1" / "cases.json"
)

SC005_REQUIRED_CODES = {
    "shift_start_time",
    "shift_end_time",
    "minimum_staff",
    "required_qualification",
    "max_consecutive_nights",
    "min_rest_hours",
    "approver_role",
}


def _pipeline(case: dict):
    return run_pipeline(build_proposal(case["message"]), message_text=case["message"])


def _predicted(case: dict) -> set[tuple[str, str]]:
    return {(field.field_code, str(field.normalized_value)) for field in _pipeline(case).fields}


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_frozen_case_intent_and_fields(case: dict) -> None:
    pipeline = _pipeline(case)
    assert pipeline.proposal.primary_intent.value == case["primary_intent"], case["id"]
    predicted = _predicted(case)
    for expected in case["expected_fields"]:
        key = (expected["field_code"], str(expected["normalized_value"]))
        assert key in predicted, f"{case['id']} missing {key}"


def test_intent_accuracy_meets_release_gate() -> None:
    correct = sum(
        1 for case in CASES if _pipeline(case).proposal.primary_intent.value == case["primary_intent"]
    )
    accuracy = correct / len(CASES)
    assert accuracy >= 0.95, f"intent accuracy {accuracy:.3f}"


def test_critical_field_f1_meets_release_gate() -> None:
    true_positive = false_positive = false_negative = 0
    for case in CASES:
        expected = {(item["field_code"], str(item["normalized_value"])) for item in case["expected_fields"]}
        predicted = _predicted(case)
        true_positive += len(expected & predicted)
        false_positive += len(predicted - expected)
        false_negative += len(expected - predicted)
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 1.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 1.0
    assert f1 >= 0.90, f"critical field F1 {f1:.3f}"


def test_expected_fields_are_sc005_critical() -> None:
    codes = {item["field_code"] for case in CASES for item in case["expected_fields"]}
    unknown = codes - CRITICAL_FIELD_CODES
    assert not unknown, f"non-critical field in eval: {sorted(unknown)}"
    assert codes >= SC005_REQUIRED_CODES


def test_sc006_conflict_fixture_is_present_and_complete() -> None:
    data = json.loads(CONFLICT_FIXTURE.read_text(encoding="utf-8"))
    categories = {case["sc006_category"] for case in data["cases"]}
    assert {
        "VALUE",
        "TIMING",
        "ROLE",
        "HARD_SOFT",
        "CROSS_SCOPE",
        "NIGHT_REST",
    } <= categories
