"""Authority status policy.

The policy answers one question only: *does this item describe something that
only an authorized hospital role may formally verify?*  It never changes a
requirement's handling status and it never confirms anything.

Safe default: when in doubt, keep ``TO_VERIFY`` (research.md Open Decisions).
"""

from __future__ import annotations

from roster_agent.domain.enums import (
    AuthorityStatus,
    DimensionCode,
    FieldStatus,
    RequirementStatus,
    RequirementType,
    RoleCode,
)
from roster_agent.domain.errors import AuthorizationDenied, DomainError

#: Dimensions whose statements typically encode hospital policy, labour rules,
#: staffing ratios or qualification requirements (FR-039/FR-041).
POLICY_SENSITIVE_DIMENSIONS: frozenset[DimensionCode] = frozenset(
    {
        DimensionCode.STAFF_QUALIFICATIONS,
        DimensionCode.SCHEDULE_CYCLE_SHIFTS,
        DimensionCode.STAFFING_COVERAGE,
        DimensionCode.HARD_CONSTRAINTS,
        DimensionCode.AVAILABILITY_LEAVE,
    }
)

#: Aspirational item types do not state an institutional rule on their own.
_NON_NORMATIVE_TYPES: frozenset[RequirementType] = frozenset(
    {
        RequirementType.PAIN_POINT,
        RequirementType.GOAL,
        RequirementType.ASSUMPTION,
        RequirementType.NFR,
        RequirementType.REPORT,
    }
)


def is_policy_related(*, requirement_type: RequirementType, dimension_code: DimensionCode) -> bool:
    if dimension_code not in POLICY_SENSITIVE_DIMENSIONS:
        return False
    return requirement_type not in _NON_NORMATIVE_TYPES


def initial_authority_status(
    *, requirement_type: RequirementType, dimension_code: DimensionCode
) -> AuthorityStatus:
    """Compute the starting authority status.  Never returns AUTHORIZED_VERIFIED."""
    if is_policy_related(requirement_type=requirement_type, dimension_code=dimension_code):
        return AuthorityStatus.TO_VERIFY
    return AuthorityStatus.NOT_REQUIRED


#: Authority statuses a verifier may set.  ``NOT_REQUIRED`` is derived, never set
#: by hand; ``AUTHORIZED_VERIFIED``/``SOURCE_PROVIDED`` require POLICY_VERIFIER.
VERIFIER_SETTABLE_STATUSES: frozenset[AuthorityStatus] = frozenset(
    {AuthorityStatus.SOURCE_PROVIDED, AuthorityStatus.AUTHORIZED_VERIFIED}
)


def allows_user_statement_confirmation(
    *,
    requirement_type: RequirementType,
    status: RequirementStatus,
    field_statuses: tuple[str, ...],
    has_discrepancy: bool,
    actor_present: bool,
) -> bool:
    """USER_STATEMENT auto-confirmation eligibility.

    Only non-normative PAIN_POINT/GOAL, TO_CONFIRM, no ambiguous field, no
    discrepancy, and a real user actor.  Confidence is never a positive gate.
    """
    if not actor_present or has_discrepancy:
        return False
    if requirement_type not in {RequirementType.PAIN_POINT, RequirementType.GOAL}:
        return False
    if status is not RequirementStatus.TO_CONFIRM:
        return False
    return FieldStatus.TO_CLARIFY.value not in field_statuses


def ensure_authority_verifier(roles: frozenset[RoleCode]) -> None:
    """Only POLICY_VERIFIER may write authority verifications (FR-039).

    TENANT_ADMIN does not inherit this right (rest-api.md §4).
    """
    if RoleCode.POLICY_VERIFIER not in roles:
        raise AuthorizationDenied(
            "Authority verification requires the POLICY_VERIFIER role",
            details={"required_role": RoleCode.POLICY_VERIFIER.value},
        )


def ensure_authority_status_untouched_by_confirmation(
    before: AuthorityStatus, after: AuthorityStatus
) -> None:
    """Confirmation must never alter authority status (constitution II)."""
    if before is not after:
        raise DomainError(
            "Confirming a requirement must not change authority_status",
            details={"before": before.value, "after": after.value},
        )


def status_for_verification_result(result: AuthorityStatus) -> AuthorityStatus:
    if result not in VERIFIER_SETTABLE_STATUSES:
        raise DomainError(
            "Only SOURCE_PROVIDED or AUTHORIZED_VERIFIED may be recorded",
            details={"result": result.value},
        )
    return result
