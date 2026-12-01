import pytest
from pydantic import ValidationError

from roster_agent.config.settings import Settings


def test_reply_defaults_are_enabled_with_ten_second_timeout() -> None:
    settings = Settings()
    assert settings.assistant_reply_enabled is True
    assert settings.assistant_reply_timeout_seconds == 10.0
    assert settings.assistant_reply_max_attempts == 2


def test_reply_kill_switch_is_configurable() -> None:
    assert Settings(assistant_reply_enabled=False).assistant_reply_enabled is False


def test_reply_timeout_is_bounded() -> None:
    with pytest.raises(ValidationError):
        Settings(assistant_reply_timeout_seconds=0)
    with pytest.raises(ValidationError):
        Settings(assistant_reply_timeout_seconds=61)


def test_reply_attempts_are_bounded() -> None:
    with pytest.raises(ValidationError):
        Settings(assistant_reply_max_attempts=0)
    with pytest.raises(ValidationError):
        Settings(assistant_reply_max_attempts=4)
