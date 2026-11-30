"""DLP frozen sample suite (SC-013).

Release gate: zero false negatives on prohibited categories; the redactable
false-reject rate stays low. Blocked text must never be stored, so the guard
raises with a safe, content-free error.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roster_agent.domain.errors import SensitiveContentRejected
from roster_agent.infrastructure.privacy.dlp import DLPGuard

CASES_PATH = Path(__file__).parent / "fixtures" / "dlp_frozen_v1" / "cases.json"
CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_frozen_dlp_suite(case: dict) -> None:
    guard = DLPGuard()
    result = guard.scan(case["text"])
    assert sorted(c.value for c in result.blocked_categories) == sorted(case["expected_blocked"])
    assert sorted(c.value for c in result.redacted_categories) == sorted(case["expected_redacted"])
    if case["expected_blocked"]:
        with pytest.raises(SensitiveContentRejected) as excinfo:
            guard.enforce(case["text"])
        assert case["text"] not in str(excinfo.value)
    else:
        assert guard.enforce(case["text"]).ruleset_version == "dlp-2026-11"


def test_redaction_removes_identifiers() -> None:
    guard = DLPGuard()
    result = guard.scan("患者姓名：张三，电话 13800138000")
    assert "张三" not in result.redacted_text
    assert "13800138000" not in result.redacted_text
    assert "[患者姓名]" in result.redacted_text
    assert "[手机号]" in result.redacted_text


def test_blocked_categories_are_never_redacted_in_place_when_enforced() -> None:
    guard = DLPGuard()
    with pytest.raises(SensitiveContentRejected):
        guard.enforce("诊断：2型糖尿病")
