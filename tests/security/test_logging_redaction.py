"""Security: structured logging whitelist (constitution V, FR-038).

Logs must never carry message text, prompts, tokens or authorization headers.
The whitelist is the enforcement point; this test makes that control verifiable.
"""

from __future__ import annotations

import pytest

from roster_agent.infrastructure.observability.logging import (
    ALLOWED_FIELDS,
    _filter_fields,
)

pytestmark = pytest.mark.security

SENSITIVE_KEYS = {
    "content",
    "content_redacted",
    "prompt",
    "token",
    "authorization",
    "password",
    "secret",
    "body",
}


def test_sensitive_keys_are_redacted_and_unknown_keys_dropped() -> None:
    cleaned = _filter_fields(
        None,
        "info",
        {
            "event": "test.event",
            "request_id": "req-1",
            "message_id": "msg-1",
            "content": "患者姓名：张三",
            "content_redacted": "患者姓名：[患者姓名]",
            "prompt": "system prompt",
            "token": "secret-token",
            "authorization": "Bearer secret",
            "password": "secret-password",
            "secret": "raw secret",
            "body": "raw request body",
            "unknown_field": "must not leak",
        },
    )
    assert cleaned["event"] == "test.event"
    assert cleaned["request_id"] == "req-1"
    assert cleaned["message_id"] == "msg-1"
    for key in SENSITIVE_KEYS:
        assert cleaned[key] == "[REDACTED]"
    assert "unknown_field" not in cleaned


def test_whitelist_contains_no_sensitive_field_names() -> None:
    lowered = {field.lower() for field in ALLOWED_FIELDS}
    leaked = {
        key
        for key in SENSITIVE_KEYS
        if any(key in field or field in key for field in lowered)
    }
    assert not leaked, f"sensitive names in logging whitelist: {sorted(leaked)}"


def test_unknown_fields_are_dropped_without_a_denied_name() -> None:
    cleaned = _filter_fields(None, "info", {"event": "x", "free_text": "hello"})
    assert cleaned == {"event": "x"}
