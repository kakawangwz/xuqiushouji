"""Ports implemented by infrastructure (keeps application free of Celery)."""

from __future__ import annotations

import uuid
from typing import Protocol, runtime_checkable

from roster_agent.application.dto.reply import (
    AssistantReplyGenerationRequest,
    ReplyGenerationResult,
    ReplyScanResult,
)


@runtime_checkable
class TaskDispatcher(Protocol):
    def enqueue_drain(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> None: ...

    def enqueue_report(self, tenant_id: uuid.UUID, report_request_id: uuid.UUID) -> None: ...


@runtime_checkable
class AssistantReplyGenerator(Protocol):
    def generate(self, request: AssistantReplyGenerationRequest) -> ReplyGenerationResult: ...


@runtime_checkable
class ReplyTextScanner(Protocol):
    def scan(self, text: str) -> ReplyScanResult: ...


class NullDispatcher:
    """Synchronous/no-op dispatcher for tests and single-process demos."""

    def __init__(self) -> None:
        self.drained: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.reports: list[tuple[uuid.UUID, uuid.UUID]] = []

    def enqueue_drain(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> None:
        self.drained.append((tenant_id, session_id))

    def enqueue_report(self, tenant_id: uuid.UUID, report_request_id: uuid.UUID) -> None:
        self.reports.append((tenant_id, report_request_id))
