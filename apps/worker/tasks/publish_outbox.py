"""Outbox publisher.

Business writes and the outbox row commit together; this task only turns
unpublished rows into Redis wake-ups.  Duplicate publishing is harmless.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text

from apps.worker.celery_app import celery_app
from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db.repositories.job_repository import OutboxRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory
from roster_agent.infrastructure.observability.logging import get_logger
from roster_agent.infrastructure.queue.notifier import Notifier

logger = get_logger(__name__)


@celery_app.task(name="publish_outbox")
def publish_outbox(limit: int = 200) -> dict[str, str]:
    settings = get_settings()
    notifier = Notifier(settings.redis_url)
    db = get_session_factory()()
    published = 0
    try:
        # The publisher is an internal process; this flag is set on its own
        # connection only and never accepted from a request.
        db.execute(text("SELECT set_config('app.outbox_publisher', 'on', true)"))
        repo = OutboxRepository(db)
        for event in repo.fetch_unpublished(limit=limit):
            event_seq = None
            if isinstance(event.payload_json, dict):
                event_seq = event.payload_json.get("event_seq")
            notifier.publish(event.aggregate_id, event_seq)
            repo.mark_published(event, datetime.now(UTC))
            published += 1
        db.commit()
    except Exception:
        db.rollback()
        logger.warning("outbox.publish_failed")
        raise
    finally:
        db.close()
    return {"status": "ok", "published": str(published)}


@celery_app.task(name="publish_outbox_beat")
def publish_outbox_beat() -> dict[str, str]:
    return publish_outbox(limit=200)
