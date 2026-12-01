"""Liveness/readiness (no authentication, root paths)."""

from __future__ import annotations

import time

import redis
from fastapi import APIRouter, Response
from sqlalchemy import text

from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db.session_factory import get_session_factory
from roster_agent.infrastructure.observability.metrics import record_db

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(response: Response) -> dict[str, object]:
    settings = get_settings()
    checks: dict[str, str] = {}
    ok = True

    db_started = time.perf_counter()
    try:
        with get_session_factory()() as db:
            db.execute(text("SELECT 1"))
            migrated = db.execute(
                text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
            ).scalar_one()
        checks["database"] = "ok"
        checks["migrations"] = "applied" if migrated else "missing"
        if not migrated:
            ok = False
    except Exception:
        checks["database"] = "error"
        ok = False
    finally:
        record_db("readiness", (time.perf_counter() - db_started) * 1000)

    try:
        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1)
        client.ping()
        client.close()
        checks["redis"] = "ok"
    except Exception:
        # Redis is not the source of truth; report it without failing readiness
        # when the pilot runs without a broker.
        checks["redis"] = "unavailable"

    checks["llm_provider"] = settings.llm_provider
    if settings.llm_provider == "http" and not settings.llm_http_endpoint:
        checks["llm_provider"] = "misconfigured"
        ok = False

    if not ok:
        response.status_code = 503
    return {"status": "ok" if ok else "degraded", "checks": checks}
