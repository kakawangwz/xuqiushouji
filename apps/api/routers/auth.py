"""Local login (transitional) and ``/auth/me``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text

from apps.api.dependencies import RequestContext, ctx, get_dispatcher, get_notifier, request_id_of
from roster_agent.application.container import build_services
from roster_agent.application.dto.api_models import LoginRequest, MeResponse, ScopeDto, TokenResponse
from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import get_session_factory

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response) -> TokenResponse:
    settings = get_settings()
    db = get_session_factory()()
    try:
        references = ReferenceRepository(db)
        auth = AuthService(settings, references)
        token, ttl = auth.login_local(payload.subject, payload.password)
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
            action="auth.login",
            resource_type="USER",
            resource_id=principal.user_id,
            request_id=request_id_of(request),
            source_ip=request.client.host if request.client else None,
        )
        db.commit()
        # HttpOnly cookie for same-origin SSE; the Bearer token is also returned
        # for API clients.
        response.set_cookie(
            "roster_session",
            token,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
            max_age=ttl,
        )
        return TokenResponse(access_token=token, expires_in=ttl)
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


@router.get("/me", response_model=MeResponse)
def me(context: RequestContext = Depends(ctx)) -> MeResponse:
    principal = context.principal
    return MeResponse(
        user_id=str(principal.user_id),
        tenant_id=str(principal.tenant_id),
        display_name=principal.display_name,
        roles=sorted(role.value for role in principal.roles),
        scopes=[
            ScopeDto(scope_type=scope.scope_type.value, scope_code=scope.scope_code)
            for scope in principal.scopes
        ],
    )
