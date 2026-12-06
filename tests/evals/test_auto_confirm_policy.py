"""Evaluation: USER_STATEMENT auto-confirmation eligibility (誤確認 0)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roster_agent.domain.enums import (
    FieldStatus,
    RequirementStatus,
    RequirementType,
)
from roster_agent.domain.requirement.policies import allows_user_statement_confirmation

pytestmark = pytest.mark.eval

CASES = json.loads(
    (Path(__file__).resolve().parent / "auto_confirm_v1" / "cases.json").read_text(encoding="utf-8")
)["cases"]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_auto_confirm_policy_case(case: dict) -> None:
    allowed = allows_user_statement_confirmation(
        requirement_type=RequirementType(case["requirement_type"]),
        status=RequirementStatus(case["status"]),
        field_statuses=tuple(case.get("field_statuses", [])),
        has_discrepancy=bool(case.get("has_discrepancy", False)),
        actor_present=bool(case.get("actor_present", True)),
    )
    assert allowed is bool(case["expected_allowed"])


def test_no_ambiguous_field_is_auto_confirmed() -> None:
    assert not allows_user_statement_confirmation(
        requirement_type=RequirementType.PAIN_POINT,
        status=RequirementStatus.TO_CONFIRM,
        field_statuses=(FieldStatus.TO_CLARIFY.value,),
        has_discrepancy=False,
        actor_present=True,
    )
