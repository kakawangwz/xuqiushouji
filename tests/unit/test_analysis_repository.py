from roster_agent.infrastructure.db import models  # noqa: F401  (register tables)
from roster_agent.infrastructure.db.base import Base
from roster_agent.infrastructure.db.repositories.analysis_repository import AnalysisRepository


def test_analysis_tables_remain_for_history_and_drift_checks() -> None:
    assert "message_analyses" in Base.metadata.tables
    assert "extracted_fields" in Base.metadata.tables
    assert "analysis_corrections" in Base.metadata.tables
    assert "analysis_feedback" in Base.metadata.tables


def test_ui_only_repository_methods_are_removed() -> None:
    assert not hasattr(AnalysisRepository, "corrections_for")
    assert not hasattr(AnalysisRepository, "add_correction")
    assert not hasattr(AnalysisRepository, "add_feedback")
    assert hasattr(AnalysisRepository, "latest_for_message")
    assert hasattr(AnalysisRepository, "fields_for")
