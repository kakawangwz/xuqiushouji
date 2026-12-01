"""Emergency access requests (T159) with RLS.

Revision ID: 0003
Revises: 0002

The table is created from the ORM metadata to keep fresh databases and upgraded
databases identical (same pattern as 0001); any future column change needs a new
migration.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from roster_agent.infrastructure.db import models  # noqa: F401  (registers tables)
from roster_agent.infrastructure.db.base import Base

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
)


def upgrade() -> None:
    table = Base.metadata.tables["emergency_access_requests"]
    table.create(bind=op.get_bind())
    op.execute("ALTER TABLE emergency_access_requests ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE emergency_access_requests FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON emergency_access_requests
          USING ({TENANT_PREDICATE})
          WITH CHECK ({TENANT_PREDICATE})
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS emergency_access_requests")
