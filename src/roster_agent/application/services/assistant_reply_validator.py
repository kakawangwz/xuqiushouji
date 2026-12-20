"""Strict validation of an LLM reply proposal (one question + grounding)."""

from __future__ import annotations

import re
from typing import Any, NoReturn

from roster_agent.application.dto.reply import AssistantReplyRequest, ReplyValidationError

_REQUIRED_KEYS = {
    "schema_version",
    "reply_text",
    "used_question_id",
    "referenced_values",
}
_ALLOWED_KEYS = _REQUIRED_KEYS | {"asked_missing_field"}
_STATUS_CLAIM_ACTIONS: dict[str, tuple[str, ...]] = {
    "已确认": ("CONFIRM", "AUTO_CONFIRM"),
    "已撤回": ("WITHDRAW",),
    "已关闭": ("CLOSE",),
    "已延后": ("DEFER",),
    "已跳过": ("SKIP",),
    "不适用": ("NOT_APPLICABLE",),
    "已跟进": ("FOLLOW_UP",),
    "已解决": ("RESOLVE_FOLLOW_UP", "CONFLICT"),
    "已取消跟进": ("CANCEL_FOLLOW_UP",),
    "冲突已解决": ("CONFLICT",),
}
_ALWAYS_FORBIDDEN_CLAIMS = ("已核验", "已发布", "已执行")


def _fail(code: str, message: str) -> NoReturn:
    raise ReplyValidationError(message, code=code)


class AssistantReplyValidator:
    def validate(self, payload: dict[str, Any], request: AssistantReplyRequest) -> str:
        if not isinstance(payload, dict):
            _fail("REPLY_INVALID_SCHEMA", "Reply proposal must be an object")
        unknown = set(payload) - _ALLOWED_KEYS
        missing = _REQUIRED_KEYS - set(payload)
        if unknown or missing:
            _fail(
                "REPLY_INVALID_SCHEMA",
                f"Reply proposal keys mismatch (missing={sorted(missing)}, unknown={sorted(unknown)})",
            )
        if payload.get("schema_version") != "1.0":
            _fail("REPLY_INVALID_SCHEMA", "Unexpected reply schema version")

        text = payload.get("reply_text")
        if not isinstance(text, str) or not text.strip():
            _fail("REPLY_EMPTY", "Reply text is empty")
        text = text.strip()
        if len(text) > 1000:
            _fail("REPLY_TOO_LONG", "Reply text exceeds 1000 characters")
        if "http://" in text or "https://" in text:
            _fail("REPLY_FORBIDDEN_URL", "Reply text must not contain URLs")

        used_question_id = payload.get("used_question_id")
        question_kind = request.generation.question_kind
        redirect = request.generation.reply_mode in {"REDIRECT", "ASK_QUESTION"}
        if redirect:
            # Redirect/explain may return null when it only uses the topic
            # anchor; if it names a planned question, it must be the selected one.
            if used_question_id is not None and (
                request.generation.question_id is None or used_question_id != request.generation.question_id
            ):
                _fail(
                    "REPLY_QUESTION_MISMATCH",
                    "used_question_id must be null or match the selected main question",
                )
        else:
            expected_question_id = (
                None
                if question_kind in {"DISCREPANCY", "CONFLICT", "NONE"}
                else request.generation.question_id
            )
            if expected_question_id is not None:
                if used_question_id != expected_question_id:
                    _fail(
                        "REPLY_QUESTION_MISMATCH",
                        "used_question_id must match the selected main question",
                    )
            elif used_question_id is not None:
                _fail(
                    "REPLY_QUESTION_MISMATCH",
                    "used_question_id must be null for this question kind",
                )

        if not redirect and question_kind == "PLANNED" and request.generation.missing_fields:
            expected_field = request.generation.missing_fields[0].field_code
            if payload.get("asked_missing_field") != expected_field:
                _fail(
                    "REPLY_MISSING_FIELD_MISMATCH",
                    "asked_missing_field must match the first missing field",
                )

        allowed_values = set(request.allowed_values)
        allowed_requirements = set(request.allowed_requirement_display_nos)
        referenced_values = payload.get("referenced_values")
        if not isinstance(referenced_values, list):
            _fail("REPLY_INVALID_SCHEMA", "referenced_values must be a list")
        if not redirect:
            for reference in referenced_values:
                if (
                    not isinstance(reference, dict)
                    or "field_code" not in reference
                    or "value" not in reference
                ):
                    _fail("REPLY_INVALID_SCHEMA", "Invalid referenced value entry")
                field_code = reference.get("field_code")
                if not isinstance(field_code, str) or not field_code:
                    _fail("REPLY_INVALID_SCHEMA", "Invalid referenced field_code")
                value = reference.get("value")
                if (field_code, str(value)) not in allowed_values:
                    _fail("REPLY_UNGROUNDED_VALUE", f"Reference to unknown value {field_code}")

        for display_no in re.findall(r"REQ-[0-9]{1,6}", text):
            if display_no not in allowed_requirements:
                _fail("REPLY_UNGROUNDED_REQUIREMENT", "Reference to unknown requirement")

        performed = set(request.generation.performed_actions)
        for phrase, actions in _STATUS_CLAIM_ACTIONS.items():
            if phrase in text and not performed.intersection(actions):
                _fail("REPLY_FORBIDDEN_STATUS_CLAIM", f"Reply must not claim {phrase}")
        for phrase in _ALWAYS_FORBIDDEN_CLAIMS:
            if phrase in text:
                _fail("REPLY_FORBIDDEN_STATUS_CLAIM", f"Reply must not claim {phrase}")
        return text
