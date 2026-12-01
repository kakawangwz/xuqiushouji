from roster_agent.domain.catalog import FIELD_DEFINITIONS
from roster_agent.infrastructure.llm.prompt_manager import PromptManager

PROMPT = PromptManager().get("analysis_proposal")


def test_prompt_manager_loads_v11_by_default() -> None:
    assert PROMPT.version == "v1.1.0"


def test_v11_prompt_lists_every_field_catalog_code() -> None:
    missing = [field.code for field in FIELD_DEFINITIONS if f"`{field.code}`" not in PROMPT.system_prompt]
    assert missing == []


def test_v11_prompt_contains_pain_point_and_exclusion_rules() -> None:
    text = PROMPT.system_prompt
    assert "pain_point" in text
    assert "goal_summary" in text
    assert "current_process_step" in text
    assert "手工排班" in text
    assert "纯问候" in text
    assert "normalized_value" in text
    assert "必须非空" in text


def test_v11_output_schema_is_strict() -> None:
    schema = PROMPT.output_schema
    assert schema["additionalProperties"] is False
    assert schema["$defs"]["fieldProposal"]["additionalProperties"] is False
    assert schema["properties"]["field_proposals"]["items"]["$ref"] == "#/$defs/fieldProposal"
