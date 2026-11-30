"""Requirement state machine (data-model.md §5.2).

Hard rules encoded here:
  * No path reaches CONFIRMED except an explicit user confirmation command.
  * CONFIRMED is never restored after conflict resolution.
  * WITHDRAWN is terminal; re-raising creates a new item linked to the old one.
"""

from __future__ import annotations

from roster_agent.domain.enums import RequirementStatus
from roster_agent.domain.errors import InvalidStateTransition

ALLOWED_TRANSITIONS: dict[RequirementStatus, frozenset[RequirementStatus]] = {
    RequirementStatus.RECORDED: frozenset(
        {
            RequirementStatus.TO_CLARIFY,
            RequirementStatus.TO_CONFIRM,
            RequirementStatus.FOLLOW_UP,
            RequirementStatus.DEFERRED,
            RequirementStatus.SKIPPED,
            RequirementStatus.NOT_APPLICABLE,
            RequirementStatus.WITHDRAWN,
        }
    ),
    RequirementStatus.TO_CLARIFY: frozenset(
        {
            RequirementStatus.TO_CONFIRM,
            RequirementStatus.FOLLOW_UP,
            RequirementStatus.DEFERRED,
            RequirementStatus.WITHDRAWN,
        }
    ),
    RequirementStatus.TO_CONFIRM: frozenset(
        {
            RequirementStatus.CONFIRMED,
            RequirementStatus.TO_CLARIFY,
            RequirementStatus.FOLLOW_UP,
            RequirementStatus.DEFERRED,
            RequirementStatus.WITHDRAWN,
            RequirementStatus.CONFLICT,
        }
    ),
    RequirementStatus.CONFIRMED: frozenset(
        {
            RequirementStatus.CONFLICT,
            RequirementStatus.TO_CONFIRM,
            RequirementStatus.WITHDRAWN,
        }
    ),
    RequirementStatus.FOLLOW_UP: frozenset(
        {
            RequirementStatus.TO_CLARIFY,
            RequirementStatus.TO_CONFIRM,
            RequirementStatus.DEFERRED,
            RequirementStatus.WITHDRAWN,
            RequirementStatus.CONFLICT,
        }
    ),
    RequirementStatus.CONFLICT: frozenset(
        {
            RequirementStatus.TO_CONFIRM,
            RequirementStatus.TO_CLARIFY,
            RequirementStatus.FOLLOW_UP,
            RequirementStatus.WITHDRAWN,
        }
    ),
    RequirementStatus.DEFERRED: frozenset(
        {
            RequirementStatus.RECORDED,
            RequirementStatus.TO_CLARIFY,
            RequirementStatus.TO_CONFIRM,
            RequirementStatus.WITHDRAWN,
        }
    ),
    RequirementStatus.SKIPPED: frozenset({RequirementStatus.RECORDED, RequirementStatus.WITHDRAWN}),
    RequirementStatus.NOT_APPLICABLE: frozenset({RequirementStatus.RECORDED, RequirementStatus.WITHDRAWN}),
    RequirementStatus.WITHDRAWN: frozenset(),
}

#: Statuses a user may request through ``POST /requirements/{id}/status``.
#: CONFIRMED and WITHDRAWN have dedicated endpoints and are excluded here.
USER_COMMAND_STATUSES: frozenset[RequirementStatus] = frozenset(
    {
        RequirementStatus.DEFERRED,
        RequirementStatus.SKIPPED,
        RequirementStatus.NOT_APPLICABLE,
        RequirementStatus.TO_CLARIFY,
        RequirementStatus.FOLLOW_UP,
    }
)

#: Statuses that make an item "active" in the ledger and report.
ACTIVE_STATUSES: frozenset[RequirementStatus] = frozenset(
    {
        RequirementStatus.RECORDED,
        RequirementStatus.TO_CLARIFY,
        RequirementStatus.TO_CONFIRM,
        RequirementStatus.CONFIRMED,
        RequirementStatus.FOLLOW_UP,
        RequirementStatus.CONFLICT,
    }
)

_INITIAL_STATUSES = frozenset(RequirementStatus)


def can_transition(current: RequirementStatus, target: RequirementStatus) -> bool:
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


def ensure_transition(current: RequirementStatus, target: RequirementStatus) -> None:
    if current == target:
        return
    if not can_transition(current, target):
        raise InvalidStateTransition(
            f"Illegal requirement transition {current.value} -> {target.value}",
            details={"from": current.value, "to": target.value},
        )


def ensure_user_command_status(target: RequirementStatus) -> None:
    if target not in USER_COMMAND_STATUSES:
        raise InvalidStateTransition(
            f"Status command does not accept target {target.value}; "
            "use the confirm/withdraw endpoints instead",
            details={"target": target.value},
        )


def status_after_conflict_resolution(previous: RequirementStatus) -> RequirementStatus:
    """Conflict resolution must re-open confirmation -- never restore CONFIRMED."""
    if previous == RequirementStatus.CONFIRMED:
        return RequirementStatus.TO_CONFIRM
    if previous == RequirementStatus.TO_CLARIFY:
        return RequirementStatus.TO_CLARIFY
    return RequirementStatus.TO_CONFIRM


def classify_initial_status(
    *, field_count: int, has_ambiguity: bool, has_conflict: bool
) -> RequirementStatus:
    """Deterministic initial status for a newly captured requirement.

    Never returns CONFIRMED (constitution I & III).
    """
    if has_conflict:
        return RequirementStatus.CONFLICT
    if has_ambiguity:
        return RequirementStatus.TO_CLARIFY
    if field_count == 0:
        return RequirementStatus.RECORDED
    return RequirementStatus.TO_CONFIRM
