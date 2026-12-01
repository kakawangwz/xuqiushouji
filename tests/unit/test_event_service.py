"""Unit: SSE payload redaction rules (contracts/sse-events.md §2)."""

from __future__ import annotations

from roster_agent.application.services.event_service import EventService


def test_agent_message_completed_keeps_content() -> None:
    safe = EventService._safe(
        "agent.message.completed",
        {"message_id": "m-1", "content": "已记录，请继续补充班次。"},
    )
    assert safe == {"message_id": "m-1", "content": "已记录，请继续补充班次。"}


def test_other_events_drop_content_and_credentials() -> None:
    safe = EventService._safe(
        "requirement.updated",
        {
            "requirement_id": "r-1",
            "content": "用户消息正文",
            "content_redacted": "脱敏正文",
            "prompt": "system prompt",
            "token": "secret",
            "authorization": "Bearer secret",
        },
    )
    assert safe == {"requirement_id": "r-1"}
