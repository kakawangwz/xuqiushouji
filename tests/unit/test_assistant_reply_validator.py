import pytest

from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    AssistantReplyRequest,
    ReplyField,
    ReplyValidationError,
)
from roster_agent.application.services.assistant_reply_validator import AssistantReplyValidator


def _request(
    question_id: str | None = "q-1",
    missing_fields: tuple[ReplyField, ...] = (),
) -> AssistantReplyRequest:
    return AssistantReplyRequest(
        generation=AssistantReplyGenerationRequest(
            message_text="普通病区夜班至少 3 个护士。",
            session_status="COLLECTING",
            scenario_type="NEW_SYSTEM",
            primary_intent="ADD_REQUIREMENT",
            question_id=question_id,
            question_text="您希望按病区确认覆盖人数吗？" if question_id else None,
            missing_fields=missing_fields,
        ),
        intents=frozenset({"ADD_REQUIREMENT"}),
        allowed_values=(("minimum_staff", "3"),),
        allowed_requirement_display_nos=("REQ-001",),
    )


def _payload(**overrides):
    payload = {
        "schema_version": "1.0",
        "reply_text": "已记录夜班至少 3 个护士。关于覆盖人数，您希望按病区确认吗？",
        "used_question_id": "q-1",
        "referenced_values": [
            {"field_code": "minimum_staff", "value": 3, "requirement_display_no": "REQ-001"}
        ],
        "referenced_requirement_display_nos": ["REQ-001"],
    }
    payload.update(overrides)
    return payload


def _assert_code(payload: dict, request: AssistantReplyRequest, code: str) -> None:
    with pytest.raises(ReplyValidationError) as exc:
        AssistantReplyValidator().validate(payload, request)
    assert exc.value.code == code


def test_accepts_a_grounded_single_question_reply() -> None:
    text = AssistantReplyValidator().validate(_payload(), _request())
    assert text.startswith("已记录夜班至少 3 个护士")


def test_rejects_multiple_questions() -> None:
    _assert_code(
        _payload(reply_text="这样安排可以吗？还需要补充吗？"),
        _request(),
        "REPLY_MULTIPLE_QUESTIONS",
    )


def test_rejects_used_question_mismatch() -> None:
    _assert_code(_payload(used_question_id="q-2"), _request(), "REPLY_QUESTION_MISMATCH")


def test_rejects_follow_up_that_ignores_first_missing_field() -> None:
    request = _request(
        missing_fields=(ReplyField(field_code="effective_period", label_zh="有效期"),)
    )

    _assert_code(
        _payload(reply_text="已记录。您希望按病区确认吗？"),
        request,
        "REPLY_MISSING_FIELD_MISMATCH",
    )


def test_accepts_follow_up_mentioning_first_missing_field() -> None:
    request = _request(
        missing_fields=(ReplyField(field_code="effective_period", label_zh="有效期"),)
    )

    text = AssistantReplyValidator().validate(
        _payload(reply_text="已记录。这项需求的有效期希望覆盖多长时间？"),
        request,
    )

    assert "有效期" in text


def test_rejects_question_id_when_no_question_is_planned() -> None:
    _assert_code(
        _payload(used_question_id="q-1"),
        _request(question_id=None),
        "REPLY_QUESTION_MISMATCH",
    )


def test_accepts_null_question_when_no_question_is_planned() -> None:
    payload = _payload(used_question_id=None, reply_text="已记录当前需求，可以继续补充或生成阶段报告。")
    text = AssistantReplyValidator().validate(payload, _request(question_id=None))
    assert "阶段报告" in text


def test_rejects_unknown_value() -> None:
    payload = _payload(
        referenced_values=[{"field_code": "minimum_staff", "value": 4}]
    )
    _assert_code(payload, _request(), "REPLY_UNGROUNDED_VALUE")


def test_rejects_unknown_requirement() -> None:
    payload = _payload(referenced_requirement_display_nos=["REQ-999"])
    _assert_code(payload, _request(), "REPLY_UNGROUNDED_REQUIREMENT")


def test_rejects_status_claims() -> None:
    _assert_code(
        _payload(reply_text="需求已确认，可以继续。"),
        _request(),
        "REPLY_FORBIDDEN_STATUS_CLAIM",
    )


def test_rejects_urls_and_overlong_text() -> None:
    _assert_code(
        _payload(reply_text="请查看 https://example.invalid。"),
        _request(),
        "REPLY_FORBIDDEN_URL",
    )
    _assert_code(_payload(reply_text="护" * 1001), _request(), "REPLY_TOO_LONG")


def test_rejects_unknown_schema_keys() -> None:
    _assert_code(_payload(extra="x"), _request(), "REPLY_INVALID_SCHEMA")
