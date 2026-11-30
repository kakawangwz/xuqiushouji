"""Request-scoped dependencies: auth, tenant context, services, request id."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session as OrmSession

from roster_agent.application.container import Services, build_services
from roster_agent.config.settings import Settings, get_settings
from roster_agent.domain.errors import Unauthenticated
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory
from roster_agent.infrastructure.queue.notifier import Notifier, NullNotifier


@dataclass
class RequestContext:
    services: Services
    principal: Principal
    request_id: str
    db: OrmSession


_notifier: Notifier | NullNotifier | None = None
_dispatcher = None


def get_notifier() -> Notifier | NullNotifier:
    global _notifier
    if _notifier is None:
        settings = get_settings()
        try:
            _notifier = Notifier(settings.redis_url)
        except Exception:
            _notifier = NullNotifier()
    return _notifier


def get_dispatcher():
    global _dispatcher
    if _dispatcher is None:
        try:
            from apps.worker.dispatcher import CeleryDispatcher

            _dispatcher = CeleryDispatcher()
        except Exception:
            from roster_agent.application.ports import NullDispatcher

            _dispatcher = NullDispatcher()
    return _dispatcher


def bearer_token(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    # Same-origin cookie mode is supported for production behind HTTPS.
    cookie = request.cookies.get("roster_session")
    if cookie:
        return cookie
    raise Unauthenticated("Authentication required")


def request_id_of(request: Request) -> str:
    return getattr(request.state, "request_id", "") or str(uuid.uuid4())


def request_context(request: Request) -> Iterator[RequestContext]:
    settings = get_settings()
    db = get_session_factory()()
    try:
        references = ReferenceRepository(db)
        auth = AuthService(settings, references)
        identity = auth.identity_from_token(bearer_token(request))
        db.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(identity.tenant_id)},
        )
        principal = auth.principal_for(identity)
        services = build_services(
            db,
            settings=settings,
            notifier=get_notifier(),
            dispatcher=get_dispatcher(),
        )
        yield RequestContext(
            services=services,
            principal=principal,
            request_id=request_id_of(request),
            db=db,
        )
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def ctx(context: RequestContext = Depends(request_context)) -> RequestContext:
    return context


def settings_dep() -> Settings:
    return get_settings()
