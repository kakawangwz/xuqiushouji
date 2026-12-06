"""Add USER_STATEMENT confirmation method and user-stated reason codes.

Revision ID: 0005
Revises: 0004

Additive check-constraint expansion; existing values remain valid.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONFIRMATION_VALUES = (
    "WEB_BUTTON",
    "EXPLICIT_TEXT",
    "REVIEW_WORKFLOW",
    "USER_STATEMENT",
)

_REASON_VALUES = (
    "INITIAL_RECORD",
    "FIELDS_INCOMPLETE",
    "NEEDS_USER_CONFIRMATION",
    "USER_CONFIRMED",
    "USER_DEFERRED",
    "USER_SKIPPED",
    "USER_NOT_APPLICABLE",
    "USER_WITHDREW",
    "FOLLOW_UP_REQUIRED",
    "CONFLICT_DETECTED",
    "CONFLICT_RESOLVED",
    "CLARIFICATION_ANSWERED",
    "REOPENED",
    "REORDERED",
    "SUPERSEDED",
    "USER_STATED",
    "USER_REJECTED_CHANGE",
)


def _check(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.drop_constraint("confirmation_method_allowed", "requirement_confirmations", type_="check")
    op.create_check_constraint(
        "confirmation_method_allowed",
        "requirement_confirmations",
        _check("confirmation_method", _CONFIRMATION_VALUES),
    )
    op.drop_constraint("reason_code_allowed", "requirement_status_history", type_="check")
    op.create_check_constraint(
        "reason_code_allowed",
        "requirement_status_history",
        _check("reason_code", _REASON_VALUES),
    )


def downgrade() -> None:
    op.drop_constraint("confirmation_method_allowed", "requirement_confirmations", type_="check")
    op.create_check_constraint(
        "confirmation_method_allowed",
        "requirement_confirmations",
        _check("confirmation_method", _CONFIRMATION_VALUES[:3]),
    )
    op.drop_constraint("reason_code_allowed", "requirement_status_history", type_="check")
    op.create_check_constraint(
        "reason_code_allowed",
        "requirement_status_history",
        _check("reason_code", _REASON_VALUES[:15]),
    )
