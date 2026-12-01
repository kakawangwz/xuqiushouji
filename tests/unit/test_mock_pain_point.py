from roster_agent.application.services.analysis_pipeline import CommandKind, run_pipeline
from roster_agent.infrastructure.llm.providers.mock import build_proposal


def test_mock_extracts_non_numeric_pain_point() -> None:
    text = "我们现在是手工排班，很费时间且难度大"
    proposal = build_proposal(text)

    assert proposal["primary_intent"] == "ADD_REQUIREMENT"
    pain_fields = [
        field for field in proposal["field_proposals"] if field["field_code"] == "pain_point"
    ]
    assert len(pain_fields) == 1
    field = pain_fields[0]
    assert field["dimension"] == "CURRENT_PROCESS_PAIN_POINTS"
    assert field["raw_text"] == text
    assert field["normalized_value"] == text
    assert field["value_type"] == "STRING"
    assert field["confidence_level"] == "MEDIUM"


def test_pain_point_flows_to_capture_command() -> None:
    text = "我们现在是手工排班，很费时间且难度大"
    result = run_pipeline(build_proposal(text), message_text=text)

    captures = [command for command in result.commands if command.kind is CommandKind.CAPTURE_FIELDS]
    assert len(captures) == 1
    assert captures[0].dimension is not None
    assert captures[0].dimension.value == "CURRENT_PROCESS_PAIN_POINTS"
    assert [field.field_code for field in captures[0].fields] == ["pain_point"]


def test_narrow_rule_does_not_capture_greetings_or_control() -> None:
    for text in ("你好", "先别问了，我想想", "今天天气不错"):
        proposal = build_proposal(text)
        assert not any(
            field["field_code"] == "pain_point" for field in proposal["field_proposals"]
        )


def test_manual_scheduling_without_pain_cue_is_not_captured() -> None:
    proposal = build_proposal("我们目前是手工排班")
    assert not any(
        field["field_code"] == "pain_point" for field in proposal["field_proposals"]
    )
