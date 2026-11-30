"""Structured logging with an explicit whitelist (FR-038, constitution V).

Nothing here can serialise a message body: callers pass identifiers and scalars.
A ``redact`` processor drops known-sensitive keys defensively as well.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

#: Only these keys survive into log records.
ALLOWED_FIELDS: frozenset[str] = frozenset(
    {
        "event",
        "request_id",
        "tenant_id",
        "user_id",
        "session_id",
        "message_id",
        "analysis_id",
        "requirement_id",
        "report_id",
        "job_id",
        "conflict_id",
        "correlation_id",
        "task_id",
        "queue",
        "duration_ms",
        "status",
        "error_code",
        "http_method",
        "http_path",
        "http_status",
        "event_type",
        "event_seq",
        "attempt",
        "level",
        "logger",
        "timestamp",
        "service",
        "environment",
    }
)

_DENY_SUBSTRINGS = ("content", "prompt", "token", "secret", "password", "authorization", "body")


def _filter_fields(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in event_dict.items():
        lowered = key.lower()
        if any(deny in lowered for deny in _DENY_SUBSTRINGS):
            cleaned[key] = "[REDACTED]"
            continue
        if key in ALLOWED_FIELDS or lowered in {"level", "timestamp", "event"}:
            cleaned[key] = value
    return cleaned


def configure_logging(level: str = "INFO", *, json_output: bool = True) -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level.upper())
    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _filter_fields,
    ]
    processors.append(
        structlog.processors.JSONRenderer(ensure_ascii=False)
        if json_output
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level.upper(), logging.INFO)),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "roster_agent") -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
