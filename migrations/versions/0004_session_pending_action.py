"""Session pending confirmation/withdrawal context.

Revision ID: 0004
Revises: 0003

Additive column; no data backfill required.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_pending_column() -> bool:
    # 0001 is generated from the live ORM metadata, so a fresh database may
    # already contain columns added by later models. Keep this migration
    # idempotent for both fresh and incrementally upgraded databases.
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("sessions")}
    return "pending_action_json" in columns


def upgrade() -> None:
    if _has_pending_column():
        return
    op.add_column(
        "sessions",
        sa.Column("pending_action_json", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    if _has_pending_column():
        op.drop_column("sessions", "pending_action_json")
