"""FastAPI application factory.

Routers only translate HTTP <-> application services.  They never mutate ORM
fields directly (constitution III) and never decide business state.
"""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from apps.api.routers import (
    admin,
    auth,
    conflicts,
    dev_auth,
    dev_reports,
    events,
    follow_ups,
    health,
    intent_inspection,
    messages,
    question_plans,
    reports,
    requirements,
    sessions,
    templates,
)
from roster_agent.application.dto.errors import ApiError, from_domain_error
from roster_agent.config.settings import get_settings
from roster_agent.domain.errors import DomainError
from roster_agent.infrastructure.observability.logging import configure_logging, get_logger
from roster_agent.infrastructure.observability.metrics import record_http
from roster_agent.infrastructure.observability.tracing import configure_tracing, span

logger = get_logger(__name__)


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        with span(
            "http.request",
            http_method=request.method,
            http_path=request.url.path,
        ) as current:
            response = await call_next(request)
            duration_ms = (time.perf_counter() - started) * 1000
            current.set_attribute("http_status", response.status_code)
            current.set_attribute("duration_ms", round(duration_ms, 2))
        route_path = getattr(request.scope.get("route"), "path", request.url.path)
        record_http(response.status_code, route_path, duration_ms)
        response.headers["X-Request-Id"] = request_id
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.is_production)
    configure_tracing()
    logger.info("api.startup", environment=settings.app_env)
    yield
    logger.info("api.shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="医院排班需求收集 Agent API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*", "Idempotency-Key"],
        expose_headers=["X-Request-Id", "ETag"],
    )

    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        status, body = from_domain_error(exc, getattr(request.state, "request_id", None))
        return JSONResponse(status_code=status, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        body = ApiError(
            code="INVALID_ARGUMENT",
            message="Request validation failed",
            request_id=getattr(request.state, "request_id", None),
            details={"errors": exc.errors()[:10]},
        )
        return JSONResponse(status_code=400, content=body.model_dump())

    app.include_router(health.router)
    api_prefix = "/api/v1"
    for router in (
        auth.router,
        templates.router,
        sessions.router,
        messages.router,
        intent_inspection.router,
        requirements.router,
        question_plans.router,
        conflicts.router,
        follow_ups.router,
        reports.router,
        events.router,
        admin.router,
    ):
        app.include_router(router, prefix=api_prefix)
    if settings.dev_auto_login_allowed:
        app.include_router(dev_auth.router, prefix=api_prefix)
    if settings.app_env in {"local", "test"}:
        app.include_router(dev_reports.router, prefix=api_prefix)
    logger.info(
        "api.dev_auto_login",
        enabled=settings.dev_auto_login_allowed,
        default_subject=settings.dev_auto_login_default_subject,
    )
    return app


app = create_app()
