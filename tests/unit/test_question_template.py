import json
from pathlib import Path

TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "templates/question_templates/hospital_roster_general/1.0.1.json"
)


def _template() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _questions() -> list[dict]:
    return [
        question
        for dimension in _template()["dimensions"]
        for question in dimension.get("questions", [])
    ]


def test_template_version_and_question_count() -> None:
    template = _template()
    assert template["version"] == "1.0.1"
    assert len(_questions()) == 20


def test_required_fields_are_non_empty_subsets() -> None:
    for question in _questions():
        required = question.get("required_fields")
        expected = question.get("expected_fields")
        assert expected, question["question_id"]
        assert required, question["question_id"]
        assert set(required).issubset(set(expected)), question["question_id"]


def test_q_goal_required_matches_question_text() -> None:
    question = next(item for item in _questions() if item["question_id"] == "Q-GOAL")

    assert set(question["required_fields"]) == {"goal_summary", "scope_org_unit"}
    assert "effective_period" in question["expected_fields"]
    assert "success_criteria" in question["expected_fields"]
