"""Celery application with isolated queues.

Queues:
  * ``session-drain`` -- per-session message processing (LLM calls)
  * ``reports``       -- snapshot generation
  * ``outbox``        -- Redis wake-up publishing

The broker only carries wake-up messages; PostgreSQL remains the source of truth.
"""

from __future__ import annotations

from celery import Celery

from roster_agent.config.settings import get_settings

settings = get_settings()

celery_app = Celery(
    "roster_agent",
    broker=settings.redis_url,
    backend=None,
    include=[
        "apps.worker.tasks.drain_session",
        "apps.worker.tasks.generate_report",
        "apps.worker.tasks.publish_outbox",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="session-drain",
    task_routes={
        "drain_session": {"queue": "session-drain"},
        "generate_report": {"queue": "reports"},
        "publish_outbox": {"queue": "outbox"},
        "publish_outbox_beat": {"queue": "outbox"},
    },
    task_time_limit=300,
    task_soft_time_limit=240,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "publish-outbox-every-5s": {
            "task": "publish_outbox_beat",
            "schedule": 5.0,
        }
    },
)
