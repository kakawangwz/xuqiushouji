"""OpenTelemetry baseline with metadata-only attributes."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

_configured = False

ALLOWED_ATTRIBUTES: frozenset[str] = frozenset(
    {
        "session_id",
        "message_id",
        "analysis_id",
        "requirement_id",
        "report_id",
        "job_id",
        "tenant_id",
        "queue",
        "status",
        "error_code",
        "attempt",
        "event_type",
        "http_method",
        "http_path",
        "http_status",
        "duration_ms",
        "event_seq",
        "provider",
        "model",
        "lease_event",
        "db_operation",
    }
)


def configure_tracing(service_name: str = "roster-agent", *, console: bool = False) -> None:
    global _configured
    if _configured:
        return
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    if console:  # local debugging only
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    _configured = True


def get_tracer(name: str = "roster_agent") -> trace.Tracer:
    return trace.get_tracer(name)


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[trace.Span]:
    safe = {k: v for k, v in attributes.items() if k in ALLOWED_ATTRIBUTES}
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as current:
        for key, value in safe.items():
            if value is not None:
                current.set_attribute(key, str(value) if not isinstance(value, str | int | bool) else value)
        yield current
