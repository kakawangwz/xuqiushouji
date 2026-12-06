"""Session lifecycle state machine (data-model.md §5.1).

LISTENING (parse but never auto follow up) and PAUSED (only control commands)
are deliberately distinct states and cannot be merged.
"""

from __future__ import annotations

from enum import StrEnum

from roster_agent.domain.enums import SessionControlCommand, SessionStatus
from roster_agent.domain.errors import DomainError, InvalidStateTransition, SessionClosed


class SessionEvent(StrEnum):
    SCOPE_IDENTIFIED = "SCOPE_IDENTIFIED"
    START_LISTENING = "START_LISTENING"
    STOP_LISTENING = "STOP_LISTENING"
    NEED_CLARIFICATION = "NEED_CLARIFICATION"
    CLARIFICATION_DONE = "CLARIFICATION_DONE"
    REQUEST_REVIEW = "REQUEST_REVIEW"
    RESUME_COLLECTING = "RESUME_COLLECTING"
    REPORT_GENERATED = "REPORT_GENERATED"
    NEW_INPUT_AFTER_REPORT = "NEW_INPUT_AFTER_REPORT"
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    CLOSE = "CLOSE"
    REOPEN = "REOPEN"


#: (current, event) -> allowed targets.  Multiple targets are resolved by
#: ``resolve_transition`` using whether blocking clarifications remain.
TRANSITIONS: dict[tuple[SessionStatus, SessionEvent], frozenset[SessionStatus]] = {
    (SessionStatus.INIT, SessionEvent.SCOPE_IDENTIFIED): frozenset({SessionStatus.COLLECTING}),
    (SessionStatus.COLLECTING, SessionEvent.START_LISTENING): frozenset({SessionStatus.LISTENING}),
    (SessionStatus.CLARIFYING, SessionEvent.START_LISTENING): frozenset({SessionStatus.LISTENING}),
    (SessionStatus.REVIEWING, SessionEvent.START_LISTENING): frozenset({SessionStatus.LISTENING}),
    (SessionStatus.REPORT_READY, SessionEvent.START_LISTENING): frozenset({SessionStatus.LISTENING}),
    (SessionStatus.LISTENING, SessionEvent.STOP_LISTENING): frozenset(
        {SessionStatus.COLLECTING, SessionStatus.CLARIFYING}
    ),
    (SessionStatus.COLLECTING, SessionEvent.NEED_CLARIFICATION): frozenset({SessionStatus.CLARIFYING}),
    (SessionStatus.CLARIFYING, SessionEvent.CLARIFICATION_DONE): frozenset({SessionStatus.COLLECTING}),
    (SessionStatus.COLLECTING, SessionEvent.REQUEST_REVIEW): frozenset({SessionStatus.REVIEWING}),
    (SessionStatus.COLLECTING, SessionEvent.REPORT_GENERATED): frozenset({SessionStatus.REPORT_READY}),
    (SessionStatus.CLARIFYING, SessionEvent.REPORT_GENERATED): frozenset({SessionStatus.REPORT_READY}),
    (SessionStatus.REVIEWING, SessionEvent.REPORT_GENERATED): frozenset({SessionStatus.REPORT_READY}),
    (SessionStatus.LISTENING, SessionEvent.REPORT_GENERATED): frozenset({SessionStatus.REPORT_READY}),
    (SessionStatus.REVIEWING, SessionEvent.RESUME_COLLECTING): frozenset(
        {SessionStatus.COLLECTING, SessionStatus.CLARIFYING}
    ),
    (SessionStatus.REPORT_READY, SessionEvent.NEW_INPUT_AFTER_REPORT): frozenset(
        {SessionStatus.COLLECTING, SessionStatus.CLARIFYING}
    ),
    (SessionStatus.COLLECTING, SessionEvent.PAUSE): frozenset({SessionStatus.PAUSED}),
    (SessionStatus.LISTENING, SessionEvent.PAUSE): frozenset({SessionStatus.PAUSED}),
    (SessionStatus.PAUSED, SessionEvent.RESUME): frozenset(
        {SessionStatus.COLLECTING, SessionStatus.CLARIFYING}
    ),
    (SessionStatus.COLLECTING, SessionEvent.CLOSE): frozenset({SessionStatus.CLOSED}),
    (SessionStatus.CLARIFYING, SessionEvent.CLOSE): frozenset({SessionStatus.CLOSED}),
    (SessionStatus.LISTENING, SessionEvent.CLOSE): frozenset({SessionStatus.CLOSED}),
    (SessionStatus.REVIEWING, SessionEvent.CLOSE): frozenset({SessionStatus.CLOSED}),
    (SessionStatus.PAUSED, SessionEvent.CLOSE): frozenset({SessionStatus.CLOSED}),
    (SessionStatus.REPORT_READY, SessionEvent.CLOSE): frozenset({SessionStatus.CLOSED}),
    (SessionStatus.CLOSED, SessionEvent.REOPEN): frozenset({SessionStatus.COLLECTING}),
}

#: Control commands exposed by ``POST /sessions/{id}/controls``.
CONTROL_COMMAND_EVENTS: dict[SessionControlCommand, SessionEvent] = {
    SessionControlCommand.LISTEN: SessionEvent.START_LISTENING,
    SessionControlCommand.PAUSE: SessionEvent.PAUSE,
    SessionControlCommand.RESUME: SessionEvent.RESUME,
    SessionControlCommand.REVIEW: SessionEvent.REQUEST_REVIEW,
    SessionControlCommand.CLOSE: SessionEvent.CLOSE,
}

#: Statuses in which normal user messages are accepted.
MSG_ACCEPTING_STATUSES: frozenset[SessionStatus] = frozenset(
    {
        SessionStatus.INIT,
        SessionStatus.COLLECTING,
        SessionStatus.LISTENING,
        SessionStatus.CLARIFYING,
        SessionStatus.REVIEWING,
        SessionStatus.REPORT_READY,
    }
)


def resolve_transition(
    current: SessionStatus,
    event: SessionEvent,
    *,
    has_open_clarifications: bool = False,
) -> SessionStatus:
    targets = TRANSITIONS.get((current, event))
    if not targets:
        raise InvalidStateTransition(
            f"Illegal session transition {current.value} --{event.value}-->",
            details={"from": current.value, "event": event.value},
        )
    if len(targets) == 1:
        return next(iter(targets))
    if has_open_clarifications and SessionStatus.CLARIFYING in targets:
        return SessionStatus.CLARIFYING
    return SessionStatus.COLLECTING


def ensure_can_accept_message(status: SessionStatus) -> None:
    if status is SessionStatus.CLOSED:
        raise SessionClosed("Session is closed; reopen it before sending messages")
    if status is SessionStatus.PAUSED:
        raise DomainError(
            "Session is paused; only RESUME/CLOSE control commands are accepted",
            details={"status": status.value, "code": "SESSION_PAUSED"},
        )
    if status not in MSG_ACCEPTING_STATUSES:
        raise DomainError(
            f"Session status {status.value} does not accept new messages",
            details={"status": status.value},
        )


def allows_auto_follow_up(status: SessionStatus) -> bool:
    """LISTENING and PAUSED never produce an automatic follow-up question."""
    return status in {
        SessionStatus.INIT,
        SessionStatus.COLLECTING,
        SessionStatus.CLARIFYING,
        SessionStatus.REVIEWING,
        SessionStatus.REPORT_READY,
    }
