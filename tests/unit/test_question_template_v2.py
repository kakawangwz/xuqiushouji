"""The 2.0.0 guided interview script is ordered, complete and catalog-safe."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from roster_agent.domain.catalog import get_catalog
from roster_agent.domain.enums import DimensionCode
from roster_agent.domain.question_plan.template import validate_template_content

TEMPLATE = (
    Path(__file__).resolve().parents[2] / "templates/question_templates/hospital_roster_general/2.0.0.json"
)


def _template() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _questions() -> list[dict]:
    return [question for group in _template()["dimensions"] for question in group["questions"]]


def test_template_version_and_question_count() -> None:
    template = _template()
    assert template["template_code"] == "hospital_roster_general"
    assert template["version"] == "2.0.0"
    assert "11 阶段" in template["label_zh"]
    assert len(_questions()) == 60


def test_question_ids_are_unique() -> None:
    ids = [question["question_id"] for question in _questions()]
    assert len(ids) == len(set(ids))


def test_required_fields_are_non_empty_subsets() -> None:
    for question in _questions():
        required = question.get("required_fields")
        expected = question.get("expected_fields")
        assert expected, question["question_id"]
        assert required, question["question_id"]
        assert set(required).issubset(set(expected)), question["question_id"]


def test_fields_belong_to_catalog_and_question_dimension() -> None:
    catalog = get_catalog()
    for group in _template()["dimensions"]:
        dimension = DimensionCode(group["dimension_code"])
        for question in group["questions"]:
            assert question["dimension_code"] == dimension.value, question["question_id"]
            for field_code in question["expected_fields"]:
                assert catalog.get(field_code).dimension is dimension, (
                    question["question_id"],
                    field_code,
                )


def test_completion_modes_are_valid_and_balanced() -> None:
    modes = Counter(question.get("completion_mode", "FIELDS") for question in _questions())
    assert set(modes) <= {"FIELDS", "ANSWER"}
    assert modes["FIELDS"] == 12
    assert modes["ANSWER"] == 48


def test_priority_order_matches_file_order() -> None:
    priorities = [question["priority"] for question in _questions()]
    assert priorities == list(range(1000, 400, -10))


def test_template_validator_accepts_the_script() -> None:
    validate_template_content(_template())
