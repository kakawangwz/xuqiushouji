import pytest
from pydantic import ValidationError

from roster_agent.config.settings import Settings


def _settings(**overrides) -> Settings:
    values = {
        "app_env": "local",
        "auth_mode": "local",
        "local_auth_secret": "x" * 40,
    }
    values.update(overrides)
    return Settings(**values)


def test_default_dev_subjects_and_subject_are_valid() -> None:
    settings = _settings()
    assert settings.dev_auto_login_default_subject == "wang.nurse"
    assert "zhao.policy" in settings.dev_auto_login_subjects
    assert settings.dev_auto_login_allowed is True


def test_comma_separated_subjects_are_parsed_and_deduplicated() -> None:
    settings = _settings(
        dev_auto_login_subjects="wang.nurse, zhao.policy,wang.nurse",
        dev_auto_login_default_subject="zhao.policy",
    )
    assert settings.dev_auto_login_subjects == ["wang.nurse", "zhao.policy"]


def test_default_subject_must_be_in_allowlist() -> None:
    with pytest.raises(ValidationError):
        _settings(
            dev_auto_login_subjects="wang.nurse",
            dev_auto_login_default_subject="zhao.policy",
        )


def test_dev_login_is_disabled_in_production() -> None:
    settings = _settings(app_env="production")
    assert settings.dev_auto_login_allowed is False


def test_dev_login_is_disabled_for_oidc() -> None:
    settings = _settings(
        auth_mode="oidc",
        oidc_issuer="https://idp.example.test",
        oidc_audience="roster",
        oidc_jwks_url="https://idp.example.test/jwks",
    )
    assert settings.dev_auto_login_allowed is False


def test_empty_allowlist_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _settings(dev_auto_login_subjects="")
