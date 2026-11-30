"""Ports implemented by infrastructure (keeps application free of Celery)."""

from __future__ import annotations

import uuid
from typing import Protocol, runtime_checkable


@runtime_checkable
class TaskDispatcher(Protocol):
    def enqueue_drain(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> None: ...

    def enqueue_report(self, tenant_id: uuid.UUID, report_request_id: uuid.UUID) -> None: ...


class NullDispatcher:
    """Synchronous/no-op dispatcher for tests and single-process demos."""

    def __init__(self) -> None:
        self.drained: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.reports: list[tuple[uuid.UUID, uuid.UUID]] = []

    def enqueue_drain(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> None:
        self.drained.append((tenant_id, session_id))

    def enqueue_report(self, tenant_id: uuid.UUID, report_request_id: uuid.UUID) -> None:
        self.reports.append((tenant_id, report_request_id))
