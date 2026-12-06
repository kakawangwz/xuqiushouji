from dataclasses import replace
from typing import Any

import pytest

from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    AssistantReplyRequest,
    ReplyAttempt,
    ReplyField,
    ReplyGenerationError,
    ReplyGenerationResult,
    ReplyLedgerItem,
    ReplyScanResult,
)
from roster_agent.application.services.assistant_reply_service import AssistantReplyService
from roster_agent.application.services.reply_context import render_reply_user_content


class FakeGenerator:
    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0
        self.requests: list[AssistantReplyGenerationRequest] = []

    def generate(self, request: AssistantReplyGenerationRequest) -> ReplyGenerationResult:
        self.calls += 1
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeScanner:
    def __init__(self, mapping: dict[str, ReplyScanResult] | None = None) -> None:
        self.mapping = mapping or {}
        self.scanned: list[str] = []

    def scan(self, text: str) -> ReplyScanResult:
        self.scanned.append(text)
        return self.mapping.get(text, ReplyScanResult(text=text, status="SAFE"))


def _request(
    *,
    question_id: str | None = "q-1",
    fallback: str | None = "我先确认一个问题：您希望按病区确认吗？",
    intents: frozenset[str] = frozenset({"ADD_REQUIREMENT"}),
    status: str = "COLLECTING",
) -> AssistantReplyRequest:
    return AssistantReplyRequest(
        generation=AssistantReplyGenerationRequest(
            message_text="普通病区夜班至少 3 个护士。",
            session_status=status,
            scenario_type="NEW_SYSTEM",
            primary_intent="ADD_REQUIREMENT",
            fields=(
                ReplyField(
                    field_code="minimum_staff",
                    label_zh="最低覆盖人数",
                    display_value="3 PERSON_PER_SHIFT",
                    raw_text="至少 3 个护士",
                ),
            ),
            open_requirements=(
                ReplyLedgerItem(display_no="REQ-001", title="最低覆盖人数：3", status="TO_CONFIRM"),
            ),
            question_id=question_id,
            question_text="您希望按病区确认吗？" if question_id else None,
            timeout_seconds=10.0,
        ),
        intents=intents,
        fallback_reply=fallback,
        allowed_values=(("minimum_staff", "3"),),
        allowed_requirement_display_nos=("REQ-001",),
    )


def _payload(**overrides: Any) -> dict[str, Any]:
    payload = {
        "schema_version": "1.0",
        "reply_text": "已记录夜班至少 3 个护士。您希望按病区确认吗？",
        "used_question_id": "q-1",
        "referenced_values": [
            {"field_code": "minimum_staff", "value": 3, "requirement_display_no": "REQ-001"}
        ],
    }
    payload.update(overrides)
    return payload


def _result(payload: dict[str, Any] | None = None) -> ReplyGenerationResult:
    return ReplyGenerationResult(
        payload=payload or _payload(),
        provider="fake",
        model="fake-model",
        prompt_version="v1.0.0",
        prompt_hash="hash",
        schema_version="1.0",
        input_tokens=10,
        output_tokens=20,
        latency_ms=5,
    )


def _error(*, retryable: bool = True, code: str = "LLM_PROVIDER_ERROR") -> ReplyGenerationError:
    return ReplyGenerationError(
        "provider failed",
        attempt=ReplyAttempt(
            provider="fake",
            model="fake-model",
            prompt_version="v1.0.0",
            prompt_hash="hash",
            schema_version="1.0",
            input_tokens=None,
            output_tokens=None,
            latency_ms=5,
            status="FAILED",
            error_code=code,
        ),
        retryable=retryable,
    )


def _service(
    generator: FakeGenerator, scanner: FakeScanner | None = None, **kwargs: Any
) -> AssistantReplyService:
    return AssistantReplyService(
        generator=generator,
        scanner=scanner or FakeScanner(),
        **kwargs,
    )


def test_reply_context_includes_message_question_and_ledger() -> None:
    request = _request()

    text = render_reply_user_content(request.generation)

    assert "<<<MESSAGE_START>>>" in text
    assert "普通病区夜班至少 3 个护士。" in text
    assert "q-1" in text
    assert "REQ-001" in text
    assert "minimum_staff" in text


def test_reply_context_lists_exact_field_values() -> None:
    text = render_reply_user_content(_request().generation)

    assert "可引用值：3 PERSON_PER_SHIFT" in text
    assert "REQ-001" in text


def test_reply_context_includes_only_first_missing_field() -> None:
    generation = replace(
        _request().generation,
        missing_fields=(
            ReplyField(field_code="effective_period", label_zh="生效周期"),
            ReplyField(field_code="success_criteria", label_zh="验收标准"),
        ),
    )

    text = render_reply_user_content(generation)

    assert "待补充字段（只追问第一个）" in text
    assert "effective_period（生效周期）" in text
    assert "success_criteria" not in text


def test_generation_does_not_duplicate_allowed_values() -> None:
    generator = FakeGenerator([_result()])
    _service(generator).compose(_request())

    generation = generator.requests[0]
    assert generation.allowed_values == ()
    assert generation.allowed_requirement_display_nos == ()
    assert generation.reply_mode == "SUBSTANTIVE"


def test_successful_llm_reply_returns_attempt_metadata() -> None:
    generator = FakeGenerator([_result()])
    outcome = _service(generator).compose(_request())

    assert outcome.source == "LLM"
    assert outcome.text == "已记录夜班至少 3 个护士。您希望按病区确认吗？"
    assert len(outcome.attempts) == 1
    assert outcome.attempts[0].status == "SUCCESS"
    assert generator.calls == 1


def test_retries_once_after_transient_failure() -> None:
    generator = FakeGenerator([_error(retryable=True), _result()])
    outcome = _service(generator).compose(_request())

    assert outcome.source == "LLM"
    assert [attempt.status for attempt in outcome.attempts] == ["FAILED", "SUCCESS"]
    assert generator.calls == 2


def test_does_not_retry_non_transient_failure() -> None:
    generator = FakeGenerator([_error(retryable=False), _result()])
    outcome = _service(generator).compose(_request())

    assert outcome.source == "FALLBACK"
    assert outcome.fallback_used is True
    assert generator.calls == 1


def test_falls_back_after_two_failures() -> None:
    generator = FakeGenerator([_error(), _error()])
    outcome = _service(generator).compose(_request())

    assert outcome.source == "FALLBACK"
    assert outcome.fallback_used is True
    assert outcome.text == "我先确认一个问题：您希望按病区确认吗？"
    assert len(outcome.attempts) == 2


def test_fallback_without_template_returns_no_text() -> None:
    generator = FakeGenerator([_error(), _error()])
    outcome = _service(generator).compose(_request(fallback=None))

    assert outcome.source == "NONE"
    assert outcome.text is None


def test_validation_failure_falls_back_without_retry() -> None:
    generator = FakeGenerator([_result(_payload(used_question_id="q-2"))])
    outcome = _service(generator).compose(_request())

    assert outcome.source == "FALLBACK"
    assert outcome.validation_error == "REPLY_QUESTION_MISMATCH"
    assert generator.calls == 1


def test_listen_intent_suppresses_even_fixed_fallback() -> None:
    generator = FakeGenerator([])
    outcome = _service(generator).compose(_request(intents=frozenset({"LISTEN"}), fallback="固定话术"))

    assert outcome.source == "NONE"
    assert outcome.text is None
    assert generator.calls == 0


def test_unknown_grounded_value_falls_back() -> None:
    generator = FakeGenerator(
        [_result(_payload(referenced_values=[{"field_code": "minimum_staff", "value": 4}]))]
    )
    outcome = _service(generator).compose(_request())

    assert outcome.validation_error == "REPLY_UNGROUNDED_VALUE"
    assert outcome.source == "FALLBACK"


def test_dlp_blocked_llm_text_uses_safe_fallback() -> None:
    llm_text = _payload()["reply_text"]
    scanner = FakeScanner(
        {
            llm_text: ReplyScanResult(text="", status="BLOCKED"),
            "我先确认一个问题：您希望按病区确认吗？": ReplyScanResult(
                text="我先确认一个问题：您希望按病区确认吗？", status="SAFE"
            ),
        }
    )
    outcome = _service(FakeGenerator([_result()]), scanner).compose(_request())

    assert outcome.dlp_blocked is True
    assert outcome.source == "FALLBACK"
    assert outcome.text == "我先确认一个问题：您希望按病区确认吗？"


def test_redactable_llm_text_is_saved_redacted() -> None:
    llm_text = _payload()["reply_text"]
    scanner = FakeScanner({llm_text: ReplyScanResult(text="已脱敏回复", status="REDACTED")})
    outcome = _service(FakeGenerator([_result()]), scanner).compose(_request())

    assert outcome.source == "LLM"
    assert outcome.text == "已脱敏回复"
    assert outcome.content_status == "REDACTED"


def test_privacy_intent_never_calls_the_llm() -> None:
    generator = FakeGenerator([])
    outcome = _service(generator).compose(
        _request(intents=frozenset({"SENSITIVE_PRIVACY"}), fallback="这个请求不能处理。")
    )

    assert outcome.source == "SAFETY"
    assert outcome.asked_question_id is None
    assert generator.calls == 0


@pytest.mark.parametrize("intent", ["OFF_TOPIC", "OUT_OF_SCOPE"])
def test_redirect_intents_call_the_llm(intent: str) -> None:
    generator = FakeGenerator([_result()])
    outcome = _service(generator).compose(_request(intents=frozenset({intent}), fallback="固定拉回话术。"))

    assert outcome.source == "LLM"
    assert generator.calls == 1


def test_redirect_fallback_does_not_mark_question_asked() -> None:
    generator = FakeGenerator([_error(), _error()])
    outcome = _service(generator).compose(
        _request(intents=frozenset({"OFF_TOPIC"}), fallback="固定拉回话术。")
    )

    assert outcome.source == "FALLBACK"
    assert outcome.text == "固定拉回话术。"
    assert outcome.asked_question_id is None


def test_product_help_uses_llm_explain() -> None:
    generator = FakeGenerator([_result()])
    outcome = _service(generator).compose(
        _request(
            intents=frozenset({"PRODUCT_HELP"}),
            fallback="我是医院排班需求收集助手。",
        )
    )

    assert outcome.source == "LLM"
    assert generator.calls == 1


def test_llm_reply_records_asked_question_id() -> None:
    outcome = _service(FakeGenerator([_result()])).compose(_request())

    assert outcome.source == "LLM"
    assert outcome.asked_question_id == "q-1"


def test_llm_reply_without_question_records_no_asked_question_id() -> None:
    outcome = _service(FakeGenerator([_result(_payload(used_question_id=None))])).compose(
        _request(question_id=None)
    )

    assert outcome.source == "LLM"
    assert outcome.asked_question_id is None


def test_template_fallback_records_asked_question_id() -> None:
    outcome = _service(FakeGenerator([_error(), _error()])).compose(_request())

    assert outcome.source == "FALLBACK"
    assert outcome.asked_question_id == "q-1"


@pytest.mark.parametrize("status", ["LISTENING", "PAUSED"])
def test_non_follow_up_states_do_not_generate(status: str) -> None:
    generator = FakeGenerator([])
    outcome = _service(generator).compose(_request(status=status, fallback=None))

    assert outcome.source == "NONE"
    assert outcome.text is None
    assert generator.calls == 0


def test_disabled_switch_uses_template_without_calling_llm() -> None:
    generator = FakeGenerator([])
    outcome = _service(generator, enabled=False).compose(_request())

    assert outcome.source == "FALLBACK"
    assert outcome.validation_error == "REPLY_DISABLED"
    assert generator.calls == 0


def test_closed_session_never_calls_the_llm() -> None:
    generator = FakeGenerator([])
    outcome = _service(generator).compose(_request(status="CLOSED"))

    assert outcome.source == "NONE"
    assert outcome.text is None
    assert generator.calls == 0


def test_redirect_accepts_null_question_and_does_not_mark_plan() -> None:
    request = _request(intents=frozenset({"OFF_TOPIC"}))
    request = replace(
        request,
        generation=replace(
            request.generation,
            missing_fields=(ReplyField(field_code="effective_period", label_zh="生效周期"),),
        ),
    )
    generator = FakeGenerator(
        [
            _result(
                _payload(
                    reply_text="我们回到排班：您希望先补充哪个单元、班次或规则？",
                    used_question_id=None,
                    referenced_values=[],
                )
            )
        ]
    )

    outcome = _service(generator).compose(request)

    assert outcome.source == "LLM"
    assert outcome.asked_question_id is None
    assert outcome.prompt_code == "redirect_reply"
    assert generator.requests[0].reply_mode == "REDIRECT"


def test_redirect_with_planned_question_id_marks_plan() -> None:
    generator = FakeGenerator(
        [_result(_payload(reply_text="先回到排班：您希望按病区确认吗？", referenced_values=[]))]
    )

    outcome = _service(generator).compose(_request(intents=frozenset({"OUT_OF_SCOPE"})))

    assert outcome.source == "LLM"
    assert outcome.asked_question_id == "q-1"
    assert outcome.prompt_code == "redirect_reply"


def test_redirect_without_planned_question_does_not_mark_plan() -> None:
    generator = FakeGenerator(
        [
            _result(
                _payload(
                    reply_text="先回到排班：您希望先补充哪部分？",
                    used_question_id=None,
                    referenced_values=[],
                )
            )
        ]
    )

    outcome = _service(generator).compose(_request(intents=frozenset({"OUT_OF_SCOPE"})))

    assert outcome.source == "LLM"
    assert outcome.asked_question_id is None
