"""Deterministic conflict rules (SC-006 high-risk set).

Covered high-risk classes:
  1. minimum headcount mismatch          -> VALUE_CONFLICT    (HIGH)
  2. shift time contradiction            -> TIMING_CONFLICT   (HIGH)
  3. approval role contradiction         -> ROLE_CONFLICT     (HIGH)
  4. HARD vs SOFT on the same statement  -> SEVERITY_CONFLICT (MEDIUM)
  5. cross-scope override                -> VALUE_CONFLICT    (MEDIUM)
  6. consecutive night / rest impossible -> TIMING_CONFLICT   (HIGH)

Only *effective* versions are compared; the same requirement's own history is
never treated as a conflict.  Semantic detection is intentionally excluded --
it comes through ``conflict_semantic`` and always needs human review.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from roster_agent.domain.enums import (
    ConflictType,
    ConstraintType,
    DetectorType,
    DimensionCode,
    ImpactLevel,
)

#: Hierarchical scope fields, broadest first.  Labels are never part of the key.
SCOPE_KEY_FIELDS: tuple[str, ...] = (
    "hospital_code",
    "campus_code",
    "department_code",
    "org_unit_code",
    "position_code",
    "role_code",
    "shift_code",
)


@dataclass(frozen=True, slots=True)
class ConflictCandidate:
    requirement_id: str
    version_no: int
    dimension_code: DimensionCode
    field_code: str
    normalized_value: Any
    scope: dict[str, str] = field(default_factory=dict)
    effective_from: date | None = None
    effective_to: date | None = None
    constraint_type: ConstraintType = ConstraintType.UNDETERMINED
    evidence_id: str | None = None


@dataclass(frozen=True, slots=True)
class ConflictHit:
    rule_code: str
    conflict_type: ConflictType
    impact_level: ImpactLevel
    detector_type: DetectorType
    description_zh: str
    other: ConflictCandidate


@dataclass(frozen=True, slots=True)
class _Key:
    dimension_code: DimensionCode
    field_code: str
    scope_key: tuple[str, ...]
    effective_from: date | None
    effective_to: date | None


def scope_key(scope: dict[str, str]) -> tuple[str, ...]:
    return tuple(f"{name}={scope[name]}" for name in SCOPE_KEY_FIELDS if scope.get(name))


def scope_is_prefix(broader: tuple[str, ...], narrower: tuple[str, ...]) -> bool:
    """True when ``broader`` is a strict hierarchical prefix of ``narrower``."""
    if len(broader) >= len(narrower):
        return False
    return narrower[: len(broader)] == broader


def periods_overlap(a: ConflictCandidate, b: ConflictCandidate) -> bool:
    if a.effective_from and b.effective_to and a.effective_from > b.effective_to:
        return False
    return not (b.effective_from and a.effective_to and b.effective_from > a.effective_to)


def _key(candidate: ConflictCandidate) -> _Key:
    return _Key(
        dimension_code=candidate.dimension_code,
        field_code=candidate.field_code,
        scope_key=scope_key(candidate.scope),
        effective_from=candidate.effective_from,
        effective_to=candidate.effective_to,
    )


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    if isinstance(value, dict) and "value" in value:
        return _as_number(value["value"])
    return None


def _norm(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip().casefold()
    return value


def _same_statement(a: ConflictCandidate, b: ConflictCandidate) -> bool:
    return _key(a) == _key(b) and periods_overlap(a, b)


def _values_differ(a: ConflictCandidate, b: ConflictCandidate) -> bool:
    left_num, right_num = _as_number(a.normalized_value), _as_number(b.normalized_value)
    if left_num is not None and right_num is not None:
        return left_num != right_num
    return _norm(a.normalized_value) != _norm(b.normalized_value)


#: Fields with a dedicated, more precise rule.  Running the generic value rule
#: as well would emit two conflicts for the same requirement pair.
_DEDICATED_RULE_FIELDS: frozenset[str] = frozenset({"shift_start_time", "shift_end_time", "approver_role"})


def _severity_rule(a: ConflictCandidate, b: ConflictCandidate) -> ConflictHit | None:
    if a.field_code in _DEDICATED_RULE_FIELDS:
        return None
    if _same_statement(a, b) and _values_differ(a, b):
        if a.constraint_type is ConstraintType.HARD and b.constraint_type is ConstraintType.HARD:
            return ConflictHit(
                rule_code="R1_VALUE_CONFLICT_HARD",
                conflict_type=ConflictType.VALUE_CONFLICT,
                impact_level=ImpactLevel.HIGH,
                detector_type=DetectorType.DETERMINISTIC,
                description_zh=(
                    f"同一范围与有效期内的 {a.field_code} 取值不一致且均为硬约束："
                    f"{a.normalized_value!r} vs {b.normalized_value!r}"
                ),
                other=b,
            )
        if ConstraintType.HARD in {a.constraint_type, b.constraint_type}:
            return ConflictHit(
                rule_code="R4_HARD_SOFT_SEVERITY",
                conflict_type=ConflictType.SEVERITY_CONFLICT,
                impact_level=ImpactLevel.MEDIUM,
                detector_type=DetectorType.DETERMINISTIC,
                description_zh=(f"{a.field_code} 同时被表达为硬约束与软偏好，需确认约束等级"),
                other=b,
            )
    return None


def _shift_time_rule(a: ConflictCandidate, b: ConflictCandidate) -> ConflictHit | None:
    if a.dimension_code is not DimensionCode.SCHEDULE_CYCLE_SHIFTS:
        return None
    if a.field_code not in {"shift_start_time", "shift_end_time"}:
        return None
    if b.dimension_code is not a.dimension_code or b.field_code != a.field_code:
        return None
    if not periods_overlap(a, b):
        return None
    same_shift = (a.scope.get("shift_code") or "") == (b.scope.get("shift_code") or "")
    if same_shift and scope_key(a.scope) == scope_key(b.scope) and _values_differ(a, b):
        return ConflictHit(
            rule_code="R2_SHIFT_TIME_CONTRADICTION",
            conflict_type=ConflictType.TIMING_CONFLICT,
            impact_level=ImpactLevel.HIGH,
            detector_type=DetectorType.DETERMINISTIC,
            description_zh=(
                f"同一班次的 {a.field_code} 定义不一致：{a.normalized_value!r} vs {b.normalized_value!r}"
            ),
            other=b,
        )
    return None


def _approver_rule(a: ConflictCandidate, b: ConflictCandidate) -> ConflictHit | None:
    if a.field_code != "approver_role" or b.field_code != "approver_role":
        return None
    if not periods_overlap(a, b):
        return None
    if scope_key(a.scope) == scope_key(b.scope) and _values_differ(a, b):
        return ConflictHit(
            rule_code="R3_APPROVER_ROLE_CONFLICT",
            conflict_type=ConflictType.ROLE_CONFLICT,
            impact_level=ImpactLevel.HIGH,
            detector_type=DetectorType.DETERMINISTIC,
            description_zh=(f"同一范围内的审批角色不一致：{a.normalized_value!r} vs {b.normalized_value!r}"),
            other=b,
        )
    return None


def _cross_scope_rule(a: ConflictCandidate, b: ConflictCandidate) -> ConflictHit | None:
    if a.dimension_code is not b.dimension_code or a.field_code != b.field_code:
        return None
    if not periods_overlap(a, b):
        return None
    key_a, key_b = scope_key(a.scope), scope_key(b.scope)
    if key_a == key_b:
        return None
    if not (scope_is_prefix(key_a, key_b) or scope_is_prefix(key_b, key_a)):
        return None
    if not _values_differ(a, b):
        return None
    if ConstraintType.HARD not in {a.constraint_type, b.constraint_type}:
        return None
    return ConflictHit(
        rule_code="R5_CROSS_SCOPE_OVERRIDE",
        conflict_type=ConflictType.VALUE_CONFLICT,
        impact_level=ImpactLevel.MEDIUM,
        detector_type=DetectorType.DETERMINISTIC,
        description_zh=(f"{a.field_code} 在不同范围层级上取值不同，医院继承规则未确认，需人工裁决"),
        other=b,
    )


def _night_rest_rule(a: ConflictCandidate, b: ConflictCandidate) -> ConflictHit | None:
    pair = {a.field_code, b.field_code}
    if pair != {"max_consecutive_nights", "shift_duration_hours"} and pair != {
        "min_rest_hours",
        "shift_duration_hours",
    }:
        return None
    if a.dimension_code not in {
        DimensionCode.HARD_CONSTRAINTS,
        DimensionCode.SCHEDULE_CYCLE_SHIFTS,
    }:
        return None
    if not periods_overlap(a, b):
        return None
    shift = a if a.field_code == "shift_duration_hours" else b
    rule = b if shift is a else a
    shift_hours = _as_number(shift.normalized_value)
    if shift_hours is None:
        return None
    if rule.field_code == "min_rest_hours":
        rest = _as_number(rule.normalized_value)
        if rest is not None and shift_hours > rest:
            return ConflictHit(
                rule_code="R6_REST_BETWEEN_SHIFTS_IMPOSSIBLE",
                conflict_type=ConflictType.TIMING_CONFLICT,
                impact_level=ImpactLevel.HIGH,
                detector_type=DetectorType.DETERMINISTIC,
                description_zh=(
                    f"班次时长 {shift_hours} 小时超过最小休息 {rest} 小时，若连续排班将无法满足休息规则"
                ),
                other=rule,
            )
    if rule.field_code == "max_consecutive_nights":
        nights = _as_number(rule.normalized_value)
        if nights is not None and nights <= 0:
            return ConflictHit(
                rule_code="R6_CONSECUTIVE_NIGHT_ZERO",
                conflict_type=ConflictType.TIMING_CONFLICT,
                impact_level=ImpactLevel.HIGH,
                detector_type=DetectorType.DETERMINISTIC,
                description_zh="连续夜班上限为 0，与已定义的夜班班次互斥",
                other=rule,
            )
    return None


RULES = (
    _severity_rule,
    _shift_time_rule,
    _approver_rule,
    _cross_scope_rule,
    _night_rest_rule,
)


def detect_conflicts(
    candidate: ConflictCandidate,
    existing: tuple[ConflictCandidate, ...],
) -> list[ConflictHit]:
    """Compare ``candidate`` against all effective versions of other requirements."""
    hits: list[ConflictHit] = []
    seen: set[tuple[str, str]] = set()
    for other in existing:
        if other.requirement_id == candidate.requirement_id:
            continue
        for rule in RULES:
            hit = rule(candidate, other)
            if hit is None:
                continue
            dedupe_key = (hit.rule_code, other.requirement_id)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            hits.append(hit)
    return hits


def conflict_dedupe_key(hit: ConflictHit) -> tuple[str, str, int]:
    return (hit.rule_code, hit.other.requirement_id, hit.other.version_no)
