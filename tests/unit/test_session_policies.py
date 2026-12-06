import pytest

from roster_agent.domain.enums import SessionStatus
from roster_agent.domain.errors import DomainError, InvalidStateTransition
from roster_agent.domain.session.policies import (
    SessionEvent,
    allows_auto_follow_up,
    ensure_can_accept_message,
    resolve_transition,
)


@pytest.mark.parametrize(
    "current",
    [SessionStatus.COLLECTING, SessionStatus.CLARIFYING, SessionStatus.REVIEWING, SessionStatus.REPORT_READY],
)
def test_listen_can_start_from_active_states(current: SessionStatus) -> None:
    assert resolve_transition(current, SessionEvent.START_LISTENING) is SessionStatus.LISTENING


@pytest.mark.parametrize("current", [SessionStatus.LISTENING, SessionStatus.CLARIFYING])
def test_close_from_listening_and_clarifying(current: SessionStatus) -> None:
    assert resolve_transition(current, SessionEvent.CLOSE) is SessionStatus.CLOSED


def test_listen_is_not_allowed_from_init() -> None:
    with pytest.raises(InvalidStateTransition):
        resolve_transition(SessionStatus.INIT, SessionEvent.START_LISTENING)


@pytest.mark.parametrize(
    "current",
    [
        SessionStatus.COLLECTING,
        SessionStatus.CLARIFYING,
        SessionStatus.REVIEWING,
        SessionStatus.LISTENING,
    ],
)
def test_report_generated_from_active_states(current: SessionStatus) -> None:
    assert resolve_transition(current, SessionEvent.REPORT_GENERATED) is SessionStatus.REPORT_READY


def test_listening_and_paused_do_not_auto_follow_up() -> None:
    assert allows_auto_follow_up(SessionStatus.LISTENING) is False
    assert allows_auto_follow_up(SessionStatus.PAUSED) is False
    assert allows_auto_follow_up(SessionStatus.COLLECTING) is True


def test_paused_rejects_ordinary_messages() -> None:
    with pytest.raises(DomainError):
        ensure_can_accept_message(SessionStatus.PAUSED)
