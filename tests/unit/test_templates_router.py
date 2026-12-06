"""Template summary exposes each dimension once, even with phase groups."""

from __future__ import annotations

import json
from pathlib import Path

from apps.api.routers.templates import _dimension_codes


def test_dimension_codes_are_deduplicated_in_first_seen_order() -> None:
    content = {
        "dimensions": [
            {"dimension_code": "GOAL_SCOPE"},
            {"dimension_code": "ROLES_DECISION"},
            {"dimension_code": "GOAL_SCOPE"},
        ]
    }

    assert _dimension_codes(content) == ["GOAL_SCOPE", "ROLES_DECISION"]


def test_missing_dimension_codes_are_ignored() -> None:
    assert _dimension_codes({}) == []
    assert _dimension_codes({"dimensions": [{"label_zh": "无维度"}]}) == []


def test_v2_script_exposes_each_dimension_once() -> None:
    path = (
        Path(__file__).resolve().parents[2]
        / "templates/question_templates/hospital_roster_general/2.0.0.json"
    )
    content = json.loads(path.read_text(encoding="utf-8"))

    codes = _dimension_codes(content)

    assert len(codes) == 17
    assert len(codes) == len(set(codes))
