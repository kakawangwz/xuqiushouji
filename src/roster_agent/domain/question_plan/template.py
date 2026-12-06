"""Validation for ordered question-script templates (interview-script spec).

Templates are Git-managed JSON.  A bad template must fail at seed/materialise
time, before a session gets half a question plan.  The validator is a pure
domain function: it only depends on the frozen Field Catalog and DimensionCode.
"""

from __future__ import annotations

from typing import Any, NoReturn

from roster_agent.domain.catalog import get_catalog
from roster_agent.domain.enums import DimensionCode
from roster_agent.domain.errors import DomainError

COMPLETION_MODES: frozenset[str] = frozenset({"FIELDS", "ANSWER"})


def _fail(message: str, **details: Any) -> NoReturn:
    raise DomainError(message, details=details)


def validate_template_content(content: dict[str, Any]) -> None:
    """Reject templates that cannot be safely materialised.

    Questions inherit ``dimension_code`` from their preceding phase group.  A
    per-question ``dimension_code`` is optional, but when present it must match
    the group (the new 2.0.0 script states it explicitly for readability).
    Missing ``required_fields`` falls back to ``expected_fields`` so the legacy
    1.0.0 template stays loadable; an explicitly empty list is rejected.
    """

    dimensions = content.get("dimensions")
    if not isinstance(dimensions, list) or not dimensions:
        _fail(
            "Template must define a non-empty dimensions list",
            template_code=content.get("template_code"),
        )

    catalog = get_catalog()
    questions: list[dict[str, Any]] = []
    question_ids: set[str] = set()

    for dimension in dimensions:
        if not isinstance(dimension, dict):
            _fail("Template dimension must be an object")
        raw_dimension = dimension.get("dimension_code")
        try:
            dimension_code = DimensionCode(raw_dimension)
        except (TypeError, ValueError):
            _fail("Unknown dimension_code in template", dimension_code=raw_dimension)
        raw_questions = dimension.get("questions", [])
        if not isinstance(raw_questions, list):
            _fail("Template questions must be a list", dimension_code=dimension_code.value)
        for question in raw_questions:
            if not isinstance(question, dict):
                _fail("Template question must be an object", dimension_code=dimension_code.value)
            question_id = question.get("question_id")
            if not isinstance(question_id, str) or not question_id.strip():
                _fail("Template question must have a non-empty question_id")
            if question_id in question_ids:
                _fail("Duplicate question_id in template", question_id=question_id)
            question_ids.add(question_id)
            questions.append(question)

            question_dimension = question.get("dimension_code")
            if question_dimension is not None and question_dimension != dimension_code.value:
                _fail(
                    "Question dimension_code must match its group",
                    question_id=question_id,
                    question_dimension=question_dimension,
                    group_dimension=dimension_code.value,
                )

            text_zh = question.get("text_zh")
            if not isinstance(text_zh, str) or not text_zh.strip():
                _fail("Template question must have text_zh", question_id=question_id)

            completion_mode = question.get("completion_mode", "FIELDS")
            if completion_mode not in COMPLETION_MODES:
                _fail(
                    "Invalid completion_mode",
                    question_id=question_id,
                    completion_mode=completion_mode,
                )

            expected = question.get("expected_fields")
            if not isinstance(expected, list) or not expected:
                _fail("expected_fields must be a non-empty list", question_id=question_id)
            if any(not isinstance(field_code, str) for field_code in expected):
                _fail("Field codes must be strings", question_id=question_id)
            raw_required = question.get("required_fields")
            required = expected if raw_required is None else raw_required
            if not isinstance(required, list) or not required:
                _fail("required_fields must be a non-empty list", question_id=question_id)
            if any(not isinstance(field_code, str) for field_code in required):
                _fail("Field codes must be strings", question_id=question_id)
            if not set(required).issubset(set(expected)):
                _fail(
                    "required_fields must be a subset of expected_fields",
                    question_id=question_id,
                )

            for field_code in expected:
                definition = catalog.get(field_code)
                if definition.dimension is not dimension_code:
                    _fail(
                        "Field does not belong to question dimension",
                        question_id=question_id,
                        field_code=field_code,
                        field_dimension=definition.dimension.value,
                        question_dimension=dimension_code.value,
                    )

            priority = question.get("priority")
            if not isinstance(priority, int) or isinstance(priority, bool):
                _fail("priority must be an integer", question_id=question_id)

            depends_on = question.get("depends_on", [])
            if not isinstance(depends_on, list) or any(not isinstance(item, str) for item in depends_on):
                _fail(
                    "depends_on must be a list of question ids",
                    question_id=question_id,
                )

    for question in questions:
        for dependency in question.get("depends_on", []):
            if dependency not in question_ids:
                _fail(
                    "depends_on references an unknown question",
                    question_id=question["question_id"],
                    dependency=dependency,
                )


__all__ = ["COMPLETION_MODES", "validate_template_content"]
