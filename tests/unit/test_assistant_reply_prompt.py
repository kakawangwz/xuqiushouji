from roster_agent.infrastructure.llm.prompt_manager import PromptManager

PROMPT = PromptManager().get("assistant_reply")


def test_reply_prompt_is_versioned_and_hashed() -> None:
    assert PROMPT.version == "v1.2.0"
    assert len(PROMPT.content_hash) == 64
    assert PROMPT.schema_version == "1.0"


def test_reply_schema_is_strict_and_bounded() -> None:
    schema = PROMPT.output_schema
    assert schema["additionalProperties"] is False
    assert schema["properties"]["reply_text"]["maxLength"] == 1000
    assert "null" in schema["properties"]["used_question_id"]["type"]
    assert schema["properties"]["referenced_values"]["maxItems"] == 20
    assert schema["properties"]["referenced_requirement_display_nos"]["maxItems"] == 20


def test_reply_prompt_enforces_one_question_and_grounding() -> None:
    text = PROMPT.system_prompt
    assert "一个" in text and "主要问题" in text
    assert "一个问号" in text
    assert "陈述句" in text
    assert "压缩成一个问句" in text
    assert "逐字复制" in text
    assert "待补充字段" in text
    assert "第一个" in text
    assert "used_question_id" in text
    assert "referenced_values" in text
    assert "不得声称" in text
    assert "已确认" in text and "已核验" in text
