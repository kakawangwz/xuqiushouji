"""Template validation: ordered scripts must be safe to materialise."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roster_agent.domain.errors import DomainError
from roster_agent.domain.question_plan.template import validate_template_content


def _question(**overrides: object) -> dict:
    base: dict[str, object] = {
        "question_id": "Q-1",
        "dimension_code": "GOAL_SCOPE",
        "text_zh": "这次建设的目标是什么？",
        "priority": 100,
        "completion_mode": "FIELDS",
        "required_fields": ["goal_summary"],
        "expected_fields": ["goal_summary", "success_criteria"],
        "depends_on": [],
    }
    base.update(overrides)
    return base


def _template(*questions: dict, dimension: str = "GOAL_SCOPE") -> dict:
    return {
        "template_code": "test_script",
        "version": "1.0.0",
        "dimensions": [
            {
                "dimension_code": dimension,
                "label_zh": "测试阶段",
                "questions": list(questions),
            }
        ],
    }


def test_valid_template_passes() -> None:
    validate_template_content(_template(_question()))


def test_duplicate_question_id_is_rejected() -> None:
    with pytest.raises(DomainError):
        validate_template_content(_template(_question(), _question()))


def test_empty_required_fields_are_rejected() -> None:
    with pytest.raises(DomainError):
        validate_template_content(_template(_question(required_fields=[])))


def test_required_fields_must_be_expected_subset() -> None:
    with pytest.raises(DomainError):
        validate_template_content(
            _template(
                _question(
                    required_fields=["goal_summary", "effective_period"],
                    expected_fields=["goal_summary"],
                )
            )
        )


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(DomainError):
        validate_template_content(_template(_question(expected_fields=["goal_summary", "diagnosis"])))


def test_cross_dimension_field_is_rejected() -> None:
    with pytest.raises(DomainError):
        validate_template_content(_template(_question(expected_fields=["goal_summary", "shift_code"])))


def test_invalid_completion_mode_is_rejected() -> None:
    with pytest.raises(DomainError):
        validate_template_content(_template(_question(completion_mode="SOMETIMES")))


def test_unknown_dependency_is_rejected() -> None:
    with pytest.raises(DomainError):
        validate_template_content(_template(_question(depends_on=["Q-MISSING"])))


def test_question_dimension_must_match_group() -> None:
    with pytest.raises(DomainError):
        validate_template_content(
            _template(_question(dimension_code="ROLES_DECISION"), dimension="GOAL_SCOPE")
        )


def test_legacy_template_without_completion_mode_passes() -> None:
    path = (
        Path(__file__).resolve().parents[2]
        / "templates/question_templates/hospital_roster_general/1.0.1.json"
    )
    validate_template_content(json.loads(path.read_text(encoding="utf-8")))
