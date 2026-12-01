from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from roster_agent.application.services.presenters import requirement_summary
from roster_agent.application.services.source_quote import select_source_quote


def _evidence(
    *,
    version: int,
    quote: str | None,
    evidence_type: str = "USER_MESSAGE",
    message_id: str = "message-1",
) -> SimpleNamespace:
    return SimpleNamespace(
        evidence_type=evidence_type,
        requirement_version_no=version,
        quote_redacted=quote,
        source_message_id=message_id,
    )


def test_prefers_current_version_user_quote() -> None:
    evidences = [
        _evidence(version=1, quote="旧版本原话", message_id="message-old"),
        _evidence(version=2, quote="当前版本原话", message_id="message-current"),
    ]

    quote, message_id = select_source_quote(evidences, current_version=2)

    assert quote == "当前版本原话"
    assert message_id == "message-current"


def test_falls_back_to_latest_historical_user_quote() -> None:
    evidences = [
        _evidence(version=1, quote="更早原话", message_id="message-1"),
        _evidence(version=2, quote="最近原话", message_id="message-2"),
    ]

    quote, message_id = select_source_quote(evidences, current_version=3)

    assert quote == "最近原话"
    assert message_id == "message-2"


def test_ignores_non_user_evidence() -> None:
    evidences = [
        _evidence(version=1, quote="AI 推断", evidence_type="AI_SUGGESTION"),
        _evidence(version=1, quote="用户确认", evidence_type="USER_CONFIRMATION"),
    ]

    assert select_source_quote(evidences, current_version=1) == (None, None)


def test_returns_none_without_evidence() -> None:
    assert select_source_quote([], current_version=1) == (None, None)


def test_requirement_summary_carries_quote_fields() -> None:
    row = SimpleNamespace(
        id=uuid4(),
        display_no="REQ-001",
        requirement_type="BUSINESS_RULE",
        status="TO_CONFIRM",
        authority_status="TO_VERIFY",
        dimension_code="STAFFING_COVERAGE",
        updated_at=datetime.now(UTC),
    )

    summary = requirement_summary(
        row,
        version_no=2,
        title="普通病区 夜班 最低覆盖人数：3",
        constraint_type="HARD",
        priority=None,
        priority_status=None,
        evidence_count=2,
        source_quote="夜班至少 3 个护士",
        source_message_id="message-1",
    )

    assert summary.source_quote == "夜班至少 3 个护士"
    assert summary.source_message_id == "message-1"
