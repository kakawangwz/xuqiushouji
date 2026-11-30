"""Celery-backed task dispatcher (application port implementation).

Enqueue failures are logged and swallowed: the message/report row is already
committed and remains discoverable via ``processing_jobs`` / ``report_requests``,
so a broker outage degrades latency, never correctness.
"""

from __future__ import annotations

import uuid

from roster_agent.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)


class CeleryDispatcher:
    def enqueue_drain(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> None:
        try:
            from apps.worker.tasks.drain_session import drain_session

            drain_session.apply_async(args=[str(tenant_id), str(session_id)])
        except Exception:
            logger.warning("dispatch.drain_failed", session_id=str(session_id))

    def enqueue_report(self, tenant_id: uuid.UUID, report_request_id: uuid.UUID) -> None:
        try:
            from apps.worker.tasks.generate_report import generate_report

            generate_report.apply_async(args=[str(tenant_id), str(report_request_id)])
        except Exception:
            logger.warning("dispatch.report_failed", report_id=str(report_request_id))
