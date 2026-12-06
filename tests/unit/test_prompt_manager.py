from roster_agent.infrastructure.llm.prompt_manager import PromptManager


def test_default_analysis_prompt_is_v12() -> None:
    prompt = PromptManager().get("analysis_proposal")
    assert prompt.version == "v1.3.0"
    assert len(prompt.content_hash) == 64


def test_prompt_versions_have_distinct_hashes() -> None:
    manager = PromptManager()
    old = manager.get("analysis_proposal", version="v1.0.0")
    new = manager.get("analysis_proposal", version="v1.1.0")
    assert old.version == "v1.0.0"
    assert new.version == "v1.1.0"
    assert old.content_hash != new.content_hash


def test_prompt_template_exposes_schema_version() -> None:
    prompt = PromptManager().get("analysis_proposal")
    assert prompt.schema_version == "1.0"
    assert prompt.output_schema["additionalProperties"] is False
