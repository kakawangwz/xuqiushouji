from roster_agent.infrastructure.llm.prompt_manager import PromptManager

PROMPT = PromptManager().get("assistant_reply")


def test_reply_prompt_is_versioned_and_hashed() -> None:
    assert PROMPT.version == "v1.5.0"
    assert len(PROMPT.content_hash) == 64
    assert PROMPT.schema_version == "1.0"


def test_reply_schema_is_strict_and_bounded() -> None:
    schema = PROMPT.output_schema
    assert schema["additionalProperties"] is False
    assert schema["properties"]["reply_text"]["maxLength"] == 1000
    assert "null" in schema["properties"]["used_question_id"]["type"]
    assert schema["properties"]["referenced_values"]["maxItems"] == 20
    assert "referenced_requirement_display_nos" not in schema["properties"]
    assert "null" in schema["properties"]["asked_missing_field"]["type"]


def test_reply_prompt_allows_alternatives_and_discrepancy() -> None:
    text = PROMPT.system_prompt
    assert "主问题" in text
    assert "不限制问号字符数量" in text
    assert "DISCREPANCY" in text
    assert "used_question_id" in text
    assert "逐字复制" in text
    assert "待补充字段" in text
    assert "第一个" in text
    assert "asked_missing_field" in text
    assert "自然改写" in text
    assert "已执行动作" in text
    assert "不得声称" in text
    assert "已确认" in text and "已核验" in text
