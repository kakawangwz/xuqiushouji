"""Initial schema (tenants/RBAC, session/message/analysis, requirement/evidence,
template/conflict/job/report/audit).

Revision ID: 0001
Revises: None

IMPORTANT -- read before editing
--------------------------------
This first migration is **bound to the ORM metadata** rather than being a frozen
copy of explicit ``op.create_table`` calls.  It is generated from
``roster_agent.infrastructure.db.models`` (the models, in turn, mirror
``specs/001-requirement-collection-mvp/data-model.md``), which guarantees that a
fresh database matches the code exactly, including CHECK constraints, partial
unique indexes and composite foreign keys.

Consequence: **any future model change requires a new explicit migration.**
Changing a model without adding a migration will make fresh databases diverge
from upgraded ones. ``python -m roster_agent.config.migration_check`` (run in CI)
compares the live database with the metadata and fails on drift, and
``tests/integration/test_migrations.py`` asserts the migration chain applies
cleanly on an empty database.

To harden this for production, replace this file with an explicit DDL snapshot
once the schema is frozen; the table list and constraints can be copied from the
migration that generates them here.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

from roster_agent.infrastructure.db.base import Base
from roster_agent.infrastructure.db import models  # noqa: F401  (registers tables)

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


TABLE_ORDER: tuple[str, ...] = (
    "tenants",
    "users",
    "role_definitions",
    "tenant_memberships",
    "membership_role_assignments",
    "membership_scopes",
    "question_template_versions",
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

#: Six system roles seeded with deterministic ids (idempotent upgrades).
ROLE_SEEDS: tuple[tuple[str, str, str], ...] = (
    ("BUSINESS_USER", "业务用户", "BUSINESS"),
    ("UNIT_MANAGER", "单元负责人", "BUSINESS"),
    ("POLICY_VERIFIER", "制度核验人", "GOVERNANCE"),
    ("PROJECT_EDITOR", "项目编辑", "BUSINESS"),
    ("TENANT_ADMIN", "租户管理员", "ADMIN"),
    ("PLATFORM_ADMIN", "平台管理员", "ADMIN"),
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    bind = op.get_bind()
    tables = [Base.metadata.tables[name] for name in TABLE_ORDER]
    Base.metadata.create_all(bind=bind, tables=tables)
    for code, display_name, category in ROLE_SEEDS:
        bind.execute(
            text(
                """
                INSERT INTO role_definitions (id, role_code, display_name, role_category)
                VALUES (gen_random_uuid(), :role_code, :display_name, :category)
                ON CONFLICT (role_code) DO NOTHING
                """
            ),
            {"role_code": code, "display_name": display_name, "category": category},
        )


def downgrade() -> None:
    bind = op.get_bind()
    tables = [Base.metadata.tables[name] for name in reversed(TABLE_ORDER)]
    Base.metadata.drop_all(bind=bind, tables=tables)
