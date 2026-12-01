"""Unit: metrics facade covers worker/lease, SSE, DB and business counters (T154)."""

from __future__ import annotations

import pytest

from roster_agent.infrastructure.observability.metrics import (
    get_metrics,
    record_business,
    record_db,
    record_lease,
    record_sse,
    record_worker,
)


def _total(name: str) -> float:
    counter = get_metrics().counters.get(name)
    return sum(counter.values.values()) if counter is not None else 0.0


def test_metric_families_increment() -> None:
    before_lease = _total("lease_events_total")
    record_lease("acquired")
    assert _total("lease_events_total") == before_lease + 1

    before_worker = _total("worker_tasks_total")
    record_worker("session-drain", "COMPLETED")
    assert _total("worker_tasks_total") == before_worker + 1

    before_sse = _total("sse_events_total")
    before_replayed = _total("sse_replayed_events_total")
    record_sse("replayed", 3)
    assert _total("sse_events_total") == before_sse + 1
    assert _total("sse_replayed_events_total") == before_replayed + 3

    before_db = _total("db_operations_total")
    before_db_ms = _total("db_duration_ms_total")
    record_db("readiness", 12.5)
    assert _total("db_operations_total") == before_db + 1
    assert _total("db_duration_ms_total") - before_db_ms == pytest.approx(12.5)

    before_business = _total("business_events_total")
    record_business(event_type="message_processed", status="COMPLETED")
    assert _total("business_events_total") == before_business + 1
