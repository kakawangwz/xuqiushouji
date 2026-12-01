"""Strict validation of an LLM reply proposal (one question + grounding)."""

from __future__ import annotations

from typing import Any, NoReturn

from roster_agent.application.dto.reply import AssistantReplyRequest, ReplyValidationError

_REQUIRED_KEYS = {
    "schema_version",
    "reply_text",
    "used_question_id",
    "referenced_values",
    "referenced_requirement_display_nos",
}
_ALLOWED_KEYS = _REQUIRED_KEYS
_FORBIDDEN_STATUS_CLAIMS = ("已确认", "已核验", "已发布", "已撤回", "已执行")


def _fail(code: str, message: str) -> NoReturn:
    raise ReplyValidationError(message, code=code)


def count_questions(text: str) -> int:
    return text.count("？") + text.count("?")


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
        if count_questions(text) > 1:
            _fail("REPLY_MULTIPLE_QUESTIONS", "Reply text contains more than one question")

        used_question_id = payload.get("used_question_id")
        expected_question_id = request.generation.question_id
        if expected_question_id is not None:
            if used_question_id != expected_question_id:
                _fail(
                    "REPLY_QUESTION_MISMATCH",
                    "used_question_id must match the selected main question",
                )
        elif used_question_id is not None:
            _fail("REPLY_QUESTION_MISMATCH", "used_question_id must be null when no question is planned")

        if request.generation.missing_fields:
            first = request.generation.missing_fields[0]
            marker = first.label_zh or first.field_code
            if marker not in text and first.field_code not in text:
                _fail(
                    "REPLY_MISSING_FIELD_MISMATCH",
                    "Reply must ask the first missing field",
                )

        allowed_values = set(request.allowed_values)
        allowed_requirements = set(request.allowed_requirement_display_nos)
        referenced_values = payload.get("referenced_values")
        if not isinstance(referenced_values, list):
            _fail("REPLY_INVALID_SCHEMA", "referenced_values must be a list")
        for reference in referenced_values:
            if not isinstance(reference, dict) or "field_code" not in reference or "value" not in reference:
                _fail("REPLY_INVALID_SCHEMA", "Invalid referenced value entry")
            field_code = reference.get("field_code")
            if not isinstance(field_code, str) or not field_code:
                _fail("REPLY_INVALID_SCHEMA", "Invalid referenced field_code")
            if (field_code, str(reference.get("value"))) not in allowed_values:
                _fail("REPLY_UNGROUNDED_VALUE", f"Reference to unknown value {field_code}")
            requirement_no = reference.get("requirement_display_no")
            if requirement_no is not None and requirement_no not in allowed_requirements:
                _fail("REPLY_UNGROUNDED_REQUIREMENT", "Reference to unknown requirement")

        referenced_requirements = payload.get("referenced_requirement_display_nos")
        if not isinstance(referenced_requirements, list):
            _fail("REPLY_INVALID_SCHEMA", "referenced_requirement_display_nos must be a list")
        for display_no in referenced_requirements:
            if display_no not in allowed_requirements:
                _fail("REPLY_UNGROUNDED_REQUIREMENT", "Reference to unknown requirement")

        for phrase in _FORBIDDEN_STATUS_CLAIMS:
            if phrase in text:
                _fail("REPLY_FORBIDDEN_STATUS_CLAIM", f"Reply must not claim {phrase}")
        return text
