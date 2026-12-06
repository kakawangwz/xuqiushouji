"""Dev-only passwordless login for the local Web harness.

This router is mounted only when ``settings.dev_auto_login_allowed`` is true
(APP_ENV=local/test and AUTH_MODE=local). It never creates users, never skips
token/principal/RLS checks, and never appears in staging/production OpenAPI.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from apps.api.dependencies import get_dispatcher, get_notifier, request_id_of
from roster_agent.application.container import build_services
from roster_agent.config.settings import get_settings
from roster_agent.domain.errors import AuthorizationDenied
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory

router = APIRouter(prefix="/auth", tags=["auth-dev"])


class DevLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str | None = Field(default=None, max_length=200)


class DevLoginResponse(BaseModel):
    access_token: str
    expires_in: int
    subject: str
    display_name: str


class DevUserResponse(BaseModel):
    subject: str
    display_name: str


def _require_allowed() -> None:
    if not get_settings().dev_auto_login_allowed:
        raise HTTPException(status_code=404)


@router.post("/dev-login", response_model=DevLoginResponse)
def dev_login(payload: DevLoginRequest, request: Request, response: Response) -> DevLoginResponse:
    _require_allowed()
    settings = get_settings()
    subject = (payload.subject or settings.dev_auto_login_default_subject).strip()
    if subject not in settings.dev_auto_login_subjects:
        raise AuthorizationDenied("Subject is not in the dev auto-login allowlist")
    db = get_session_factory()()
    try:
        references = ReferenceRepository(db)
        auth = AuthService(settings, references)
        token, ttl, display_name = auth.dev_login(subject)
        identity = auth.identity_from_token(token)
        db.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(identity.tenant_id)},
        )
        principal = auth.principal_for(identity)
        services = build_services(db, settings=settings, notifier=get_notifier(), dispatcher=get_dispatcher())
        services.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="auth.dev_login",
            resource_type="USER",
            resource_id=principal.user_id,
            request_id=request_id_of(request),
            source_ip=request.client.host if request.client else None,
            after={"subject": subject},
        )
        db.commit()
        response.set_cookie(
            "roster_session",
            token,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
            max_age=ttl,
        )
        return DevLoginResponse(
            access_token=token,
            expires_in=ttl,
            subject=subject,
            display_name=display_name,
        )
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


@router.get("/dev-users", response_model=list[DevUserResponse])
def dev_users() -> list[DevUserResponse]:
    _require_allowed()
    settings = get_settings()
    db = get_session_factory()()
    try:
        auth = AuthService(settings, ReferenceRepository(db))
        return [
            DevUserResponse(subject=subject, display_name=display_name)
            for subject, display_name in auth.dev_users(settings.dev_auto_login_subjects)
        ]
    finally:
        db.close()
