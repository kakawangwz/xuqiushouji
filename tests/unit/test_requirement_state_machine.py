"""Requirement state machine (constitution II, SC-003)."""

from __future__ import annotations

import pytest

from roster_agent.domain.enums import DimensionCode, RequirementStatus, RequirementType
from roster_agent.domain.errors import DomainError, InvalidStateTransition
from roster_agent.domain.requirement.policies import (
    ensure_authority_status_untouched_by_confirmation,
    initial_authority_status,
)
from roster_agent.domain.requirement.transitions import (
    ALLOWED_TRANSITIONS,
    USER_COMMAND_STATUSES,
    classify_initial_status,
    ensure_transition,
    ensure_user_command_status,
    status_after_conflict_resolution,
)

S = RequirementStatus


def test_no_transition_reaches_confirmed_automatically() -> None:
    # Only an explicit TO_CONFIRM -> CONFIRMED edge exists.
    sources = {current for current, targets in ALLOWED_TRANSITIONS.items() if S.CONFIRMED in targets}
    assert sources == {S.TO_CONFIRM}


def test_confirmed_cannot_be_restored_after_conflict_resolution() -> None:
    assert status_after_conflict_resolution(S.CONFIRMED) is S.TO_CONFIRM
    assert status_after_conflict_resolution(S.FOLLOW_UP) is S.TO_CONFIRM
    assert status_after_conflict_resolution(S.TO_CLARIFY) is S.TO_CLARIFY


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (S.RECORDED, S.WITHDRAWN),
        (S.TO_CONFIRM, S.CONFIRMED),
        (S.TO_CONFIRM, S.CONFLICT),
        (S.CONFIRMED, S.CONFLICT),
        (S.DEFERRED, S.RECORDED),
        (S.SKIPPED, S.RECORDED),
    ],
)
def test_allowed_transitions(current: RequirementStatus, target: RequirementStatus) -> None:
    ensure_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (S.WITHDRAWN, S.RECORDED),
        (S.RECORDED, S.CONFIRMED),
        (S.SKIPPED, S.CONFIRMED),
        (S.NOT_APPLICABLE, S.CONFIRMED),
        (S.CONFIRMED, S.SKIPPED),
    ],
)
def test_illegal_transitions(current: RequirementStatus, target: RequirementStatus) -> None:
    with pytest.raises(InvalidStateTransition):
        ensure_transition(current, target)


def test_status_command_cannot_confirm_or_withdraw() -> None:
    assert S.CONFIRMED not in USER_COMMAND_STATUSES
    assert S.WITHDRAWN not in USER_COMMAND_STATUSES
    with pytest.raises(InvalidStateTransition):
        ensure_user_command_status(S.CONFIRMED)


def test_confidence_never_yields_confirmed() -> None:
    for field_count in (0, 1, 5):
        for has_ambiguity in (False, True):
            status = classify_initial_status(
                field_count=field_count, has_ambiguity=has_ambiguity, has_conflict=False
            )
            assert status is not S.CONFIRMED


def test_policy_requirement_starts_to_verify() -> None:
    assert (
        initial_authority_status(
            requirement_type=RequirementType.BUSINESS_RULE,
            dimension_code=DimensionCode.HARD_CONSTRAINTS,
        ).value
        == "TO_VERIFY"
    )
    assert (
        initial_authority_status(
            requirement_type=RequirementType.PAIN_POINT,
            dimension_code=DimensionCode.HARD_CONSTRAINTS,
        ).value
        == "NOT_REQUIRED"
    )


def test_confirmation_must_not_change_authority_status() -> None:
    from roster_agent.domain.enums import AuthorityStatus

    ensure_authority_status_untouched_by_confirmation(AuthorityStatus.TO_VERIFY, AuthorityStatus.TO_VERIFY)
    with pytest.raises(DomainError):
        ensure_authority_status_untouched_by_confirmation(
            AuthorityStatus.TO_VERIFY, AuthorityStatus.AUTHORIZED_VERIFIED
        )
