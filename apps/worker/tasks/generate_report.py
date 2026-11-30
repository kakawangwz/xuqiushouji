"""Generate a report snapshot in a REPEATABLE READ transaction (US6)."""

from __future__ import annotations

import uuid

from apps.worker.celery_app import celery_app
from roster_agent.application.container import build_services
from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db.session_factory import read_scope, session_scope
from roster_agent.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)


@celery_app.task(name="generate_report", bind=True, max_retries=2)
def generate_report(self, tenant_id: str, report_request_id: str) -> dict[str, str]:
    tid = uuid.UUID(tenant_id)
    rid = uuid.UUID(report_request_id)
    settings = get_settings()
    try:
        with read_scope(tid, isolation="REPEATABLE READ") as db:
            services = build_services(db, settings=settings)
            snapshot = services.report_service.generate(tid, rid)
            db.commit()
        logger.info(
            "report.generated",
            report_id=str(snapshot.id),
            report_version=snapshot.report_version,
        )
        return {"status": "succeeded", "report_id": str(snapshot.id)}
    except Exception as exc:
        with session_scope(tid) as db:
            services = build_services(db, settings=settings)
            request = services.reports.get(tid, rid)
            if request is not None:
                request.status = "FAILED"
                request.error_code = type(exc).__name__
                db.flush()
        logger.warning("report.failed", report_request_id=str(rid), error_code=type(exc).__name__)
        raise
