from roster_agent.infrastructure.llm.providers.mock import build_proposal


def _intents(content: str) -> set[str]:
    proposal = build_proposal(content)
    return {proposal["primary_intent"], *proposal["secondary_intents"]}


def test_confirm_words_are_not_misread_as_reject() -> None:
    for content in ("确认，不用再问别的。", "不错，按最新更新。", "好的，确认。"):
        proposal = build_proposal(content)
        assert "CONFIRM_REQUIREMENT" in _intents(content)
        assert proposal["confirmation_decision"] == "CONFIRM"


def test_explicit_rejection_words_still_reject() -> None:
    proposal = build_proposal("不对，按之前的。")
    assert "CONFIRM_REQUIREMENT" in _intents("不对，按之前的。")
    assert proposal["confirmation_decision"] == "REJECT"


def test_business_sentence_with_confirm_is_not_a_confirmation_intent() -> None:
    assert "CONFIRM_REQUIREMENT" not in _intents("需要护士长确认班表。")


def test_explicit_requirement_number_is_returned_as_reference() -> None:
    proposal = build_proposal("确认 REQ-002。")
    assert proposal["requirement_references"] == [
        {
            "display_no": "REQ-002",
            "reference_reason": "用户在消息中明确引用该需求编号",
        }
    ]
