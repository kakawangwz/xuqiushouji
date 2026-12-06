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
    question_kind: str = "PLANNED",
    performed_actions: tuple[str, ...] = (),
    reply_mode: str = "SUBSTANTIVE",
) -> AssistantReplyRequest:
    return AssistantReplyRequest(
        generation=AssistantReplyGenerationRequest(
            message_text="普通病区夜班至少 3 个护士。",
            session_status="COLLECTING",
            scenario_type="NEW_SYSTEM",
            primary_intent="ADD_REQUIREMENT",
            question_id=question_id,
            question_text="您希望按病区确认覆盖人数吗？" if question_id else None,
            question_kind=question_kind,
            performed_actions=performed_actions,
            reply_mode=reply_mode,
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


def test_allows_multiple_question_marks_within_the_main_question() -> None:
    text = AssistantReplyValidator().validate(
        _payload(reply_text="您希望按病区确认？还是按科室确认？", referenced_values=[]),
        _request(),
    )
    assert "病区" in text


def test_rejects_used_question_mismatch() -> None:
    _assert_code(_payload(used_question_id="q-2"), _request(), "REPLY_QUESTION_MISMATCH")


def test_rejects_follow_up_without_missing_field_declaration() -> None:
    request = _request(missing_fields=(ReplyField(field_code="effective_period", label_zh="有效期"),))

    _assert_code(
        _payload(reply_text="已记录。您希望按病区确认吗？", referenced_values=[]),
        request,
        "REPLY_MISSING_FIELD_MISMATCH",
    )


def test_accepts_natural_follow_up_with_correct_declaration() -> None:
    request = _request(missing_fields=(ReplyField(field_code="effective_period", label_zh="有效期"),))

    text = AssistantReplyValidator().validate(
        _payload(
            reply_text="已记录。这套排班方案希望覆盖多长时间？",
            referenced_values=[],
            asked_missing_field="effective_period",
        ),
        request,
    )

    assert "覆盖多长时间" in text


def test_rejects_follow_up_with_wrong_declared_field() -> None:
    request = _request(missing_fields=(ReplyField(field_code="effective_period", label_zh="有效期"),))

    _assert_code(
        _payload(
            reply_text="已记录。您希望按病区确认吗？",
            referenced_values=[],
            asked_missing_field="success_criteria",
        ),
        request,
        "REPLY_MISSING_FIELD_MISMATCH",
    )


def test_redirect_reply_ignores_business_value_grounding() -> None:
    request = _request(reply_mode="REDIRECT")

    text = AssistantReplyValidator().validate(
        _payload(
            reply_text="您好，我是排班需求收集助手。我们回到排班：您希望先补充哪个单元？",
            referenced_values=[{"field_code": "minimum_staff", "value": 99}],
        ),
        request,
    )

    assert "您好" in text


def test_redirect_reply_still_rejects_status_claims() -> None:
    _assert_code(
        _payload(reply_text="需求已确认，我们继续。", referenced_values=[]),
        _request(reply_mode="REDIRECT"),
        "REPLY_FORBIDDEN_STATUS_CLAIM",
    )


def test_rejects_question_id_when_no_question_is_planned() -> None:
    _assert_code(
        _payload(used_question_id="q-1"),
        _request(question_id=None),
        "REPLY_QUESTION_MISMATCH",
    )


def test_accepts_null_question_when_no_question_is_planned() -> None:
    payload = _payload(
        used_question_id=None, reply_text="已记录当前需求，可以继续补充或生成阶段报告。", referenced_values=[]
    )
    text = AssistantReplyValidator().validate(payload, _request(question_id=None))
    assert "阶段报告" in text


def test_allows_known_value_with_natural_paraphrase() -> None:
    payload = _payload(
        reply_text="已记录夜班至少三名护士。您希望按病区确认吗？",
        referenced_values=[{"field_code": "minimum_staff", "value": 3}],
    )

    text = AssistantReplyValidator().validate(payload, _request())

    assert "三名护士" in text


def test_rejects_unknown_value() -> None:
    payload = _payload(referenced_values=[{"field_code": "minimum_staff", "value": 4}])
    _assert_code(payload, _request(), "REPLY_UNGROUNDED_VALUE")


def test_rejects_unknown_requirement() -> None:
    payload = _payload(reply_text="已记录 REQ-999 的内容。", referenced_values=[])
    _assert_code(payload, _request(), "REPLY_UNGROUNDED_REQUIREMENT")


def test_rejects_status_claims() -> None:
    _assert_code(
        _payload(reply_text="需求已确认，可以继续。", referenced_values=[]),
        _request(),
        "REPLY_FORBIDDEN_STATUS_CLAIM",
    )


def test_allows_status_claim_after_performed_action() -> None:
    text = AssistantReplyValidator().validate(
        _payload(reply_text="需求已确认，可以继续补充。", referenced_values=[]),
        _request(performed_actions=("CONFIRM",)),
    )
    assert "已确认" in text


def test_allows_auto_confirm_status_claim() -> None:
    text = AssistantReplyValidator().validate(
        _payload(reply_text="已确认这是您当前的痛点。", referenced_values=[]),
        _request(performed_actions=("AUTO_CONFIRM",)),
    )
    assert "已确认" in text


def test_accepts_discrepancy_question_with_null_question_id() -> None:
    text = AssistantReplyValidator().validate(
        _payload(
            reply_text="之前夜班是 2 人，现在改成 3 人，按最新 3 人更新吗？",
            used_question_id=None,
            referenced_values=[],
        ),
        _request(question_id=None, question_kind="DISCREPANCY"),
    )
    assert "按最新" in text


def test_rejects_question_id_in_discrepancy_mode() -> None:
    _assert_code(
        _payload(reply_text="之前 2 人，现在 3 人，按最新更新吗？"),
        _request(question_kind="DISCREPANCY"),
        "REPLY_QUESTION_MISMATCH",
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
