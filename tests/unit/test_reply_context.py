from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    ReplyField,
    ReplyLedgerItem,
)
from roster_agent.application.services.reply_context import render_reply_user_content


def _request(**overrides) -> AssistantReplyGenerationRequest:
    data = {
        "message_text": "普通病区夜班至少 3 个护士。",
        "session_status": "COLLECTING",
        "scenario_type": "NEW_SYSTEM",
        "primary_intent": "ADD_REQUIREMENT",
        "fields": (
            ReplyField(
                field_code="minimum_staff",
                label_zh="最低覆盖人数",
                display_value="3 PERSON_PER_SHIFT",
                raw_text="至少 3 个护士",
                exact_value="3",
            ),
        ),
        "missing_fields": (ReplyField(field_code="effective_period", label_zh="有效期"),),
        "question_id": "Q-GOAL",
        "question_text": "这次需求收集主要想解决排班中的什么问题？",
        "open_requirements": tuple(
            ReplyLedgerItem(display_no=f"REQ-{i:03d}", title=f"需求 {i}", status="TO_CONFIRM")
            for i in range(1, 8)
        ),
        "timeout_seconds": 10.0,
    }
    data.update(overrides)
    return AssistantReplyGenerationRequest(**data)


def test_substantive_context_is_bounded_and_grounded() -> None:
    text = render_reply_user_content(_request())
    assert "可引用值：3" in text
    assert "待补充字段（只追问第一个）" in text
    assert "有效期" in text
    assert text.count("- REQ-") == 5
    for removed in ("操作类型", "风险标记", "已记录需求维度数", "允许的补充问题", "歧义："):
        assert removed not in text
    assert len(text) < 3000


def test_redirect_context_has_no_ledger_or_fields() -> None:
    text = render_reply_user_content(
        _request(
            reply_mode="REDIRECT",
            consecutive_off_topic=2,
            topic_anchor="人员配置/覆盖需求",
        )
    )
    assert "回复模式：REDIRECT" in text
    assert "连续跑题次数：2" in text
    assert "最近收集主题：人员配置/覆盖需求" in text
    assert "本轮抽取字段" not in text
    assert "相关台账" not in text


def test_redirect_context_uses_the_actual_intent() -> None:
    text = render_reply_user_content(_request(reply_mode="REDIRECT", primary_intent="OUT_OF_SCOPE"))

    assert "回复模式：OUT_OF_SCOPE" in text
    assert "本轮主意图：OUT_OF_SCOPE" in text
