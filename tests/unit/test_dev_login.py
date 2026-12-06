from __future__ import annotations

import uuid
from types import SimpleNamespace

import jwt
import pytest

from roster_agent.config.settings import Settings
from roster_agent.domain.enums import MembershipStatus, UserStatus
from roster_agent.infrastructure.auth.service import LOCAL_ISSUER, AuthError, AuthService


class FakeReferences:
    def __init__(self, users, memberships):
        self.users = users
        self.memberships = memberships
        self.user_contexts: list[str] = []
        self.session = SimpleNamespace(execute=self._execute)

    def _execute(self, statement, params):
        self.user_contexts.append(str(params["user_id"]))

    def user_by_external_identity(self, issuer: str, subject: str):
        return self.users.get((issuer, subject))

    def memberships_for_user(self, user_id):
        return self.memberships.get(user_id, [])


def _user(subject: str, *, status: str = UserStatus.ACTIVE.value):
    return SimpleNamespace(
        id=uuid.uuid4(),
        external_issuer=LOCAL_ISSUER,
        external_subject=subject,
        display_name=f"{subject}-display",
        status=status,
    )


def _membership(user_id: uuid.UUID, *, status: str = MembershipStatus.ACTIVE.value):
    return SimpleNamespace(
        id=uuid.uuid4(),
        user_id=user_id,
        tenant_id=uuid.uuid4(),
        status=status,
    )


def _service(users, memberships) -> AuthService:
    settings = Settings(
        app_env="test",
        auth_mode="local",
        local_auth_secret="x" * 40,
    )
    return AuthService(settings, FakeReferences(users, memberships))


def test_dev_login_issues_a_real_local_token() -> None:
    user = _user("wang.nurse")
    membership = _membership(user.id)
    service = _service({(LOCAL_ISSUER, "wang.nurse"): user}, {user.id: [membership]})

    token, ttl, display_name = service.dev_login("wang.nurse")

    claims = jwt.decode(
        token,
        service.settings.local_auth_secret,
        algorithms=["HS256"],
        issuer=LOCAL_ISSUER,
    )
    assert claims["sub"] == str(user.id)
    assert claims["tenant_id"] == str(membership.tenant_id)
    assert claims["membership_id"] == str(membership.id)
    assert ttl == service.settings.local_auth_token_ttl_seconds
    assert display_name == "wang.nurse-display"
    assert service.references.user_contexts == [str(user.id)]


def test_dev_login_rejects_unknown_subject() -> None:
    service = _service({}, {})
    with pytest.raises(AuthError):
        service.dev_login("missing.user")


def test_dev_login_rejects_disabled_user() -> None:
    user = _user("wang.nurse", status=UserStatus.DISABLED.value)
    service = _service({(LOCAL_ISSUER, "wang.nurse"): user}, {user.id: []})
    with pytest.raises(AuthError):
        service.dev_login("wang.nurse")


def test_dev_login_rejects_user_without_membership() -> None:
    user = _user("wang.nurse")
    service = _service({(LOCAL_ISSUER, "wang.nurse"): user}, {user.id: []})
    with pytest.raises(AuthError):
        service.dev_login("wang.nurse")


def test_dev_users_only_returns_resolvable_active_users() -> None:
    user = _user("wang.nurse")
    disabled = _user("disabled.user", status=UserStatus.DISABLED.value)
    service = _service(
        {
            (LOCAL_ISSUER, "wang.nurse"): user,
            (LOCAL_ISSUER, "disabled.user"): disabled,
        },
        {user.id: [_membership(user.id)], disabled.id: []},
    )

    assert service.dev_users(["wang.nurse", "missing.user", "disabled.user"]) == [
        ("wang.nurse", "wang.nurse-display")
    ]
