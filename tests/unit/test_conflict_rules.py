"""Deterministic conflict rules (SC-006 high-risk set)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from roster_agent.domain.conflict.rules import ConflictCandidate, detect_conflicts
from roster_agent.domain.enums import ConflictType, ConstraintType, DimensionCode, ImpactLevel

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "conflicts" / "high_risk_v1" / "cases.json"

SC006_CATEGORIES = {
    "VALUE",
    "TIMING",
    "ROLE",
    "HARD_SOFT",
    "CROSS_SCOPE",
    "NIGHT_REST",
}


def candidate(
    *,
    requirement_id: str = "req-a",
    field_code: str = "minimum_staff",
    value: object,
    dimension: DimensionCode = DimensionCode.STAFFING_COVERAGE,
    scope: dict[str, str] | None = None,
    constraint: ConstraintType = ConstraintType.HARD,
    effective_from: date | None = None,
    effective_to: date | None = None,
) -> ConflictCandidate:
    return ConflictCandidate(
        requirement_id=requirement_id,
        version_no=1,
        dimension_code=dimension,
        field_code=field_code,
        normalized_value=value,
        scope=scope or {"org_unit_code": "WARD_GENERAL", "shift_code": "NIGHT"},
        constraint_type=constraint,
        effective_from=effective_from,
        effective_to=effective_to,
    )


def test_hard_value_mismatch_is_high_impact() -> None:
    hits = detect_conflicts(candidate(value=2), (candidate(requirement_id="req-b", value=3),))
    assert len(hits) == 1
    assert hits[0].conflict_type is ConflictType.VALUE_CONFLICT
    assert hits[0].impact_level is ImpactLevel.HIGH
    assert hits[0].rule_code == "R1_VALUE_CONFLICT_HARD"


def test_hard_soft_mismatch_is_severity_conflict() -> None:
    hits = detect_conflicts(
        candidate(value=2, constraint=ConstraintType.SOFT),
        (candidate(requirement_id="req-b", value=3),),
    )
    assert len(hits) == 1
    assert hits[0].conflict_type is ConflictType.SEVERITY_CONFLICT
    assert hits[0].impact_level is ImpactLevel.MEDIUM


def test_same_value_is_not_a_conflict() -> None:
    assert detect_conflicts(candidate(value=3), (candidate(requirement_id="req-b", value=3),)) == []


def test_same_requirement_history_is_not_a_conflict() -> None:
    assert detect_conflicts(candidate(value=2), (candidate(value=3),)) == []


def test_non_overlapping_effective_periods_are_not_a_conflict() -> None:
    hits = detect_conflicts(
        candidate(value=2, effective_from=date(2026, 1, 1), effective_to=date(2026, 6, 30)),
        (
            candidate(
                requirement_id="req-b",
                value=3,
                effective_from=date(2026, 7, 1),
                effective_to=date(2026, 12, 31),
            ),
        ),
    )
    assert hits == []


def test_shift_time_contradiction() -> None:
    hits = detect_conflicts(
        candidate(
            field_code="shift_start_time",
            value="20:00",
            dimension=DimensionCode.SCHEDULE_CYCLE_SHIFTS,
        ),
        (
            candidate(
                requirement_id="req-b",
                field_code="shift_start_time",
                value="21:00",
                dimension=DimensionCode.SCHEDULE_CYCLE_SHIFTS,
            ),
        ),
    )
    assert len(hits) == 1
    assert hits[0].conflict_type is ConflictType.TIMING_CONFLICT
    assert hits[0].impact_level is ImpactLevel.HIGH


def test_approver_role_contradiction() -> None:
    hits = detect_conflicts(
        candidate(field_code="approver_role", value="护士长", dimension=DimensionCode.ROLES_DECISION),
        (
            candidate(
                requirement_id="req-b",
                field_code="approver_role",
                value="科主任",
                dimension=DimensionCode.ROLES_DECISION,
            ),
        ),
    )
    assert len(hits) == 1
    assert hits[0].conflict_type is ConflictType.ROLE_CONFLICT


def test_cross_scope_override_needs_human_review() -> None:
    hits = detect_conflicts(
        candidate(value=2, scope={"hospital_code": "H1"}),
        (candidate(requirement_id="req-b", value=3, scope={"hospital_code": "H1", "org_unit_code": "ICU"}),),
    )
    assert len(hits) == 1
    assert hits[0].rule_code == "R5_CROSS_SCOPE_OVERRIDE"
    assert hits[0].impact_level is ImpactLevel.MEDIUM


def test_shift_longer_than_min_rest_is_impossible() -> None:
    hits = detect_conflicts(
        candidate(
            field_code="shift_duration_hours",
            value=12,
            dimension=DimensionCode.SCHEDULE_CYCLE_SHIFTS,
        ),
        (
            candidate(
                requirement_id="req-b",
                field_code="min_rest_hours",
                value=11,
                dimension=DimensionCode.HARD_CONSTRAINTS,
            ),
        ),
    )
    assert len(hits) == 1
    assert hits[0].rule_code == "R6_REST_BETWEEN_SHIFTS_IMPOSSIBLE"
    assert hits[0].impact_level is ImpactLevel.HIGH


def _load_fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _candidate_from(payload: dict) -> ConflictCandidate:
    effective_from = payload.get("effective_from")
    effective_to = payload.get("effective_to")
    return ConflictCandidate(
        requirement_id=str(payload["requirement_id"]),
        version_no=int(payload.get("version_no", 1)),
        dimension_code=DimensionCode(payload["dimension_code"]),
        field_code=str(payload["field_code"]),
        normalized_value=payload["normalized_value"],
        scope={str(key): str(value) for key, value in payload.get("scope", {}).items()},
        effective_from=date.fromisoformat(effective_from) if effective_from else None,
        effective_to=date.fromisoformat(effective_to) if effective_to else None,
        constraint_type=ConstraintType(payload.get("constraint_type", "UNDETERMINED")),
        evidence_id=payload.get("evidence_id"),
    )


_FIXTURE_DATA = _load_fixture()
_CASES = _FIXTURE_DATA["cases"]


@pytest.mark.parametrize("case", _CASES, ids=[case["id"] for case in _CASES])
def test_frozen_high_risk_conflict_set(case: dict) -> None:
    hits = detect_conflicts(
        _candidate_from(case["candidate"]),
        tuple(_candidate_from(item) for item in case["existing"]),
    )
    observed = [(hit.rule_code, hit.conflict_type.value, hit.impact_level.value) for hit in hits]
    expected = [(item["rule_code"], item["conflict_type"], item["impact_level"]) for item in case["expected"]]
    assert observed == expected, f"{case['id']}: expected {expected}, observed {observed}"


def test_frozen_set_covers_all_sc006_categories() -> None:
    categories = {case["sc006_category"] for case in _CASES}
    assert categories >= SC006_CATEGORIES


def test_fixture_set_is_frozen() -> None:
    assert _FIXTURE_DATA["fixture_set"] == "high_risk_v1"
    assert _CASES, "frozen set must not be empty"
