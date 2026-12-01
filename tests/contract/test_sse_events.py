"""Contract: SSE replay honours ``Last-Event-ID`` (contracts/sse-events.md §1/§6).

The stream is a notification channel, not a state source: reconnecting with a
cursor must return exactly the persisted ``session_events`` after that cursor,
in order, without duplicates and without sensitive payload fields.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.contract

BASE = "/api/v1"


def _events(settings, principal, session_id: uuid.UUID):
    with session_scope(principal.tenant_id) as db:
        services = build_services(db, settings=settings, dispatcher=NullDispatcher())
        return services.events.replay(principal.tenant_id, session_id, 0)


def _read_until(lines, latest: int) -> tuple[list[int], list[dict[str, Any]]]:
    """Read SSE blocks until ``latest`` arrives; the stream itself never ends."""
    seqs: list[int] = []
    payloads: list[dict[str, Any]] = []
    current: dict[str, str] = {}
    for line in lines:
        if line == "":
            if "id" in current:
                seqs.append(int(current["id"]))
                payloads.append(json.loads(current.get("data", "{}")))
                if seqs[-1] == latest:
                    return seqs, payloads
            current = {}
            continue
        if line.startswith(":"):
            continue
        if line.startswith("id: "):
            current["id"] = line[4:]
        elif line.startswith("data: "):
            current["data"] = line[6:]
    return seqs, payloads


def test_last_event_id_replays_only_newer_events(
    api_client, business_headers, requirement_factory, principal_bundle
) -> None:
    settings, principal = principal_bundle
    fixture = requirement_factory()
    session_id = uuid.UUID(str(fixture["session_id"]))

    events = _events(settings, principal, session_id)
    assert len(events) >= 2, "the fixture must persist several session events"
    seqs = [event.event_seq for event in events]
    assert seqs == sorted(seqs), "event_seq must be strictly increasing"
    assert len(set(seqs)) == len(seqs), "(session_id, event_seq) must be unique"

    cursor = seqs[len(seqs) // 2]
    expected = [seq for seq in seqs if seq > cursor]
    latest = expected[-1]

    with api_client.stream(
        "GET",
        f"{BASE}/sessions/{session_id}/events",
        headers={
            **business_headers,
            "Accept": "text/event-stream",
            "Last-Event-ID": str(cursor),
        },
        timeout=15.0,
    ) as response:
        assert response.status_code == 200
        received, payloads = _read_until(response.iter_lines(), latest)

    assert received == expected, "replay must return exactly the events after the cursor"
    assert min(received) > cursor
    for payload in payloads:
        for forbidden in ("content_redacted", "prompt", "token", "authorization"):
            assert forbidden not in payload
