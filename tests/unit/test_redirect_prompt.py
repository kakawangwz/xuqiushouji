from roster_agent.infrastructure.llm.prompt_manager import PromptManager

PROMPT = PromptManager().get("redirect_reply")


def test_redirect_prompt_is_versioned_and_slim() -> None:
    assert PROMPT.version == "v1.1.0"
    assert len(PROMPT.content_hash) == 64
    schema = PROMPT.output_schema
    assert schema["additionalProperties"] is False
    assert "referenced_requirement_display_nos" not in schema["properties"]


def test_redirect_prompt_covers_three_modes_and_pull_back() -> None:
    text = PROMPT.system_prompt
    for marker in ("OFF_TOPIC", "OUT_OF_SCOPE", "ASK_QUESTION", "不执行真实排班", "审批发布", "拉回"):
        assert marker in text
    assert "used_question_id" in text
    assert "不得引入与排班无关" in text
    assert "referenced_values" in text
    assert "必须为空数组" in text
