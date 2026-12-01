"""Minimal metrics facade (OpenTelemetry counters/histograms).

Kept behind a thin wrapper so API, worker and tests share labels and units.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from opentelemetry import metrics


class _InMemoryCounter:
    def __init__(self) -> None:
        self.values: dict[tuple[tuple[str, str], ...], float] = defaultdict(float)

    def add(self, amount: float, attributes: dict[str, str] | None = None) -> None:
        key = tuple(sorted((attributes or {}).items()))
        self.values[key] += amount


@dataclass
class Metrics:
    """Counter set for API, worker/lease, LLM, SSE, DB and business quality."""

    meter: metrics.Meter | None = None
    counters: dict[str, _InMemoryCounter] = field(default_factory=dict)

    def increment(self, name: str, amount: float = 1.0, **labels: str) -> None:
        counter = self.counters.setdefault(name, _InMemoryCounter())
        counter.add(amount, {k: str(v) for k, v in labels.items()})


_METRICS = Metrics()


def get_metrics() -> Metrics:
    return _METRICS


def record_http(status: int, path: str, duration_ms: float) -> None:
    _METRICS.increment("api_requests_total", 1, status=str(status), path=path)
    _METRICS.increment("api_request_duration_ms_total", duration_ms, path=path)


def record_llm(provider: str, status: str, latency_ms: float, input_tokens: int | None) -> None:
    _METRICS.increment("llm_calls_total", 1, provider=provider, status=status)
    _METRICS.increment("llm_latency_ms_total", latency_ms, provider=provider)
    if input_tokens:
        _METRICS.increment("llm_input_tokens_total", input_tokens, provider=provider)


def record_business(**labels: str) -> None:
    _METRICS.increment("business_events_total", 1, **labels)


def record_reply(
    *,
    source: str,
    fallback: bool,
    validation_error: str | None,
    dlp_blocked: bool,
    latency_ms: float,
) -> None:
    _METRICS.increment("reply_compositions_total", 1, source=source)
    _METRICS.increment("reply_latency_ms_total", latency_ms, source=source)
    if fallback:
        _METRICS.increment("reply_fallbacks_total", 1, reason=validation_error or "UNKNOWN")
    if validation_error:
        _METRICS.increment("reply_validation_failures_total", 1, reason=validation_error)
    if dlp_blocked:
        _METRICS.increment("reply_dlp_blocked_total", 1)


def record_lease(event: str) -> None:
    _METRICS.increment("lease_events_total", 1, event=event)


def record_worker(queue: str, status: str) -> None:
    _METRICS.increment("worker_tasks_total", 1, queue=queue, status=status)


def record_sse(event: str, count: int = 0) -> None:
    _METRICS.increment("sse_events_total", 1, event=event)
    if count:
        _METRICS.increment("sse_replayed_events_total", count, event=event)


def record_db(operation: str, duration_ms: float) -> None:
    _METRICS.increment("db_operations_total", 1, operation=operation)
    _METRICS.increment("db_duration_ms_total", duration_ms, operation=operation)
