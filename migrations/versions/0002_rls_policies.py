"""Row-level security, reference-table privileges and outbox publisher policy.

Revision ID: 0002
Revises: 0001

Fail-closed behaviour: when ``app.tenant_id`` is not set,
``current_setting('app.tenant_id', true)`` is NULL, every policy predicate is
NULL (false), and no tenant-owned row is visible.

Identity tables additionally expose a *self* SELECT policy keyed to
``app.user_id`` (set only from a verified token), because authentication must
resolve memberships before a tenant id is known.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_OWNED_TABLES: tuple[str, ...] = (
    "tenant_memberships",
    "membership_role_assignments",
    "membership_scopes",
    "sessions",
    "messages",
    "message_analyses",
    "extracted_fields",
    "analysis_corrections",
    "analysis_feedback",
    "requirements",
    "requirement_versions",
    "requirement_field_values",
    "requirement_confirmations",
    "requirement_status_history",
    "authority_verifications",
    "evidences",
    "follow_ups",
    "session_question_nodes",
    "conflicts",
    "conflict_requirements",
    "processing_jobs",
    "session_processing_leases",
    "outbox_events",
    "session_events",
    "report_requests",
    "report_snapshots",
    "audit_events",
    "deletion_requests",
    "llm_calls",
)

GLOBAL_REFERENCE_TABLES: tuple[str, ...] = (
    "tenants",
    "users",
    "role_definitions",
    "question_template_versions",
)

TENANT_PREDICATE = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
)


def upgrade() -> None:
    for table in TENANT_OWNED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {table}
              USING ({TENANT_PREDICATE})
              WITH CHECK ({TENANT_PREDICATE})
            """
        )

    # Authentication must find its own memberships before a tenant is known.
    op.execute(
        f"""
        CREATE POLICY tenant_memberships_self_read ON tenant_memberships
          FOR SELECT
          USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        """
    )

    # The outbox publisher is an internal process; it sets this GUC on its own
    # connection. It never comes from an HTTP request.
    op.execute(
        """
        CREATE POLICY outbox_publisher_read ON outbox_events
          FOR SELECT
          USING (current_setting('app.outbox_publisher', true) = 'on')
        """
    )

    # Runtime account must be read-only on global reference tables.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
            -- Grant first, then take write access back from reference tables.
            GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_runtime;
            REVOKE INSERT, UPDATE, DELETE ON
              tenants, users, role_definitions, question_template_versions
              FROM app_runtime;
            GRANT SELECT ON
              tenants, users, role_definitions, question_template_versions
              TO app_runtime;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS outbox_publisher_read ON outbox_events")
    op.execute("DROP POLICY IF EXISTS tenant_memberships_self_read ON tenant_memberships")
    for table in reversed(TENANT_OWNED_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
            GRANT INSERT, UPDATE, DELETE ON
              tenants, users, role_definitions, question_template_versions
              TO app_runtime;
          END IF;
        END
        $$;
        """
    )
