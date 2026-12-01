"""Contract: reply LLM calls are audited without storing message text."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.contract


def test_reply_attempt_and_fallback_are_audited(api_client, requirement_factory, principal_bundle) -> None:
    requirement = requirement_factory()
    _settings, principal = principal_bundle
    message_id = requirement["message_id"]

    with session_scope(principal.tenant_id) as db:
        calls = db.execute(
            text(
                "SELECT status, prompt_version, prompt_hash, schema_version "
                "FROM llm_calls WHERE tenant_id = :tenant_id AND message_id = :message_id "
                "AND prompt_version LIKE 'assistant_reply/%'"
            ),
            {"tenant_id": str(principal.tenant_id), "message_id": str(message_id)},
        ).fetchall()
        audit_actions = (
            db.execute(
                text(
                    "SELECT action FROM audit_events WHERE tenant_id = :tenant_id "
                    "AND resource_id = :message_id AND action = 'reply.fallback'"
                ),
                {"tenant_id": str(principal.tenant_id), "message_id": str(message_id)},
            )
            .scalars()
            .all()
        )

    assert calls, "reply attempts must be recorded in llm_calls"
    assert all(row.prompt_version == "assistant_reply/v1.2.0" for row in calls)
    assert all(row.prompt_hash for row in calls)
    assert all(row.schema_version == "1.0" for row in calls)
    assert "reply.fallback" in audit_actions
