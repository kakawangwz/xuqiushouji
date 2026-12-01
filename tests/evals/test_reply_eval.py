"""Deterministic reply-composition eval suite (reply_v1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    AssistantReplyRequest,
    ReplyAttempt,
    ReplyField,
    ReplyGenerationError,
    ReplyGenerationResult,
    ReplyScanResult,
)
from roster_agent.application.services.assistant_reply_service import AssistantReplyService

pytestmark = pytest.mark.eval

EVAL_DIR = Path(__file__).resolve().parent / "reply_v1"
CASES = json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8"))["cases"]
FALLBACK_TEXT = "我先确认一个问题：您希望按病区确认吗？"


class CaseGenerator:
    def __init__(self, case: dict) -> None:
        self.case = case
        self.calls = 0
        self.requests: list[AssistantReplyGenerationRequest] = []

    def generate(self, request: AssistantReplyGenerationRequest) -> ReplyGenerationResult:
        self.calls += 1
        self.requests.append(request)
        if self.calls <= int(self.case.get("generator_failures", 0)):
            raise ReplyGenerationError(
                "timeout",
                attempt=ReplyAttempt(
                    provider="eval",
                    model="eval",
                    prompt_version="v1.2.0",
                    prompt_hash="hash",
                    schema_version="1.0",
                    input_tokens=None,
                    output_tokens=None,
                    latency_ms=1,
                    status="FAILED",
                    error_code="LLM_PROVIDER_ERROR",
                ),
                retryable=True,
            )
        return ReplyGenerationResult(
            payload={
                "schema_version": "1.0",
                "reply_text": self.case.get("reply_text", "已记录当前需求。"),
                "used_question_id": self.case.get("used_question_id"),
                "referenced_values": self.case.get("referenced_values", []),
                "referenced_requirement_display_nos": self.case.get(
                    "referenced_requirement_display_nos", []
                ),
            },
            provider="eval",
            model="eval",
            prompt_version="v1.2.0",
            prompt_hash="hash",
            schema_version="1.0",
        )


class CaseScanner:
    def __init__(self, case: dict) -> None:
        self.case = case

    def scan(self, text: str) -> ReplyScanResult:
        if self.case.get("scanner_status") == "BLOCKED" and text == self.case.get("reply_text"):
            return ReplyScanResult(text="", status="BLOCKED")
        if self.case.get("scanner_status") == "REDACTED" and text == self.case.get("reply_text"):
            return ReplyScanResult(text="已脱敏回复", status="REDACTED")
        return ReplyScanResult(text=text, status="SAFE")


def _request(case: dict) -> AssistantReplyRequest:
    question_id = case.get("question_id", "q-1")
    question_text = case.get(
        "question_text", "您希望按病区确认吗？" if question_id else None
    )
    generation = AssistantReplyGenerationRequest(
        message_text="普通病区夜班至少 3 个护士。",
        session_status="COLLECTING",
        scenario_type="NEW_SYSTEM",
        primary_intent="ADD_REQUIREMENT",
        question_id=question_id,
        question_text=question_text,
        missing_fields=tuple(
            ReplyField(field_code=code, label_zh=label)
            for code, label in case.get("missing_fields", [])
        ),
        timeout_seconds=10.0,
    )
    return AssistantReplyRequest(
        generation=generation,
        intents=frozenset({"ADD_REQUIREMENT"}),
        fallback_reply=FALLBACK_TEXT,
        allowed_values=(("minimum_staff", "3"),),
        allowed_requirement_display_nos=("REQ-001",),
    )


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_reply_eval_case(case: dict) -> None:
    generator = CaseGenerator(case)
    service = AssistantReplyService(
        generator=generator,
        scanner=CaseScanner(case),
    )

    outcome = service.compose(_request(case))

    assert outcome.source == case["expected_source"], case["id"]
    if case.get("expected_validation_error"):
        assert outcome.validation_error == case["expected_validation_error"]
    if case.get("expected_text_contains"):
        assert outcome.text and case["expected_text_contains"] in outcome.text
    if case.get("expected_content_status"):
        assert outcome.content_status == case["expected_content_status"]
    if case.get("missing_fields"):
        first = case["missing_fields"][0]
        assert generator.requests[0].missing_fields[0].field_code == first[0]
        assert generator.requests[0].missing_fields[0].label_zh == first[1]
