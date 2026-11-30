"""Controlled seed for tenant, demo users, roles and the published template.

Runs with the migration/seed account (``MIGRATION_DATABASE_URL``), never the
runtime account.  It is idempotent: re-running updates nothing that already
exists.

Usage:
    uv run python -m roster_agent.config.seed \
        --tenant-code pilot-hospital \
        --template-code hospital_roster_general \
        --template-version 1.0.0 \
        --with-demo-users
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import MembershipStatus, RoleCode, ScopeType
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.models.audit import AuditEvent
from roster_agent.infrastructure.db.models.question_plan import QuestionTemplateVersion
from roster_agent.infrastructure.db.models.tenant import (
    MembershipRoleAssignment,
    MembershipScope,
    Tenant,
    TenantMembership,
    User,
)
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.observability.logging import configure_logging, get_logger

logger = get_logger(__name__)

TEMPLATE_ROOT = Path(__file__).resolve().parents[3] / "templates" / "question_templates"

DEMO_USERS: tuple[dict[str, object], ...] = (
    {
        "subject": "wang.nurse",
        "display_name": "王护士长",
        "password": "Pilot-Ward-2026!",
        "roles": (RoleCode.BUSINESS_USER, RoleCode.UNIT_MANAGER),
        "scopes": ((ScopeType.ORG_UNIT, "WARD_GENERAL"),),
    },
    {
        "subject": "li.editor",
        "display_name": "李项目编辑",
        "password": "Pilot-Editor-2026!",
        "roles": (RoleCode.PROJECT_EDITOR,),
        "scopes": (),
    },
    {
        "subject": "zhao.policy",
        "display_name": "赵制度核验人",
        "password": "Pilot-Policy-2026!",
        "roles": (RoleCode.POLICY_VERIFIER,),
        "scopes": ((ScopeType.ORG_UNIT, "WARD_GENERAL"),),
    },
    {
        "subject": "admin.tenant",
        "display_name": "租户管理员",
        "password": "Pilot-Tenant-2026!",
        "roles": (RoleCode.TENANT_ADMIN,),
        "scopes": (),
    },
    {
        "subject": "admin.platform.one",
        "display_name": "平台管理员一",
        "password": "Pilot-Platform-2026!",
        "roles": (RoleCode.PLATFORM_ADMIN,),
        "scopes": (),
    },
    {
        "subject": "admin.platform.two",
        "display_name": "平台管理员二",
        "password": "Pilot-Platform-2026!",
        "roles": (RoleCode.PLATFORM_ADMIN,),
        "scopes": (),
    },
)


def _sha256(text_value: str) -> str:
    return hashlib.sha256(text_value.encode("utf-8")).hexdigest()


def seed(
    *,
    tenant_code: str,
    template_code: str,
    template_version: str,
    with_demo_users: bool,
) -> None:
    settings = get_settings()
    if settings.is_production:
        raise SystemExit("Seeding demo data is refused in production")
    engine = create_engine(settings.migration_database_url, future=True)
    with Session(engine, expire_on_commit=False) as db:
        references = ReferenceRepository(db)
        tenant = references.tenant_by_code(tenant_code)
        if tenant is None:
            tenant = Tenant(code=tenant_code, name=f"{tenant_code}（试点医院）", timezone="Asia/Shanghai")
            db.add(tenant)
            db.flush()
            logger.info("seed.tenant_created", tenant_id=str(tenant.id))

        template = _seed_template(db, template_code, template_version)
        db.flush()

        if with_demo_users:
            for definition in DEMO_USERS:
                _seed_user(db, tenant, references, definition)

        db.add(
            AuditEvent(
                tenant_id=tenant.id,
                action="reference.seeded",
                resource_type="TEMPLATE_VERSION",
                resource_id=str(template.id),
                result_status="SUCCESS",
                after_json_redacted={
                    "template_code": template.template_code,
                    "version": template.version,
                    "content_hash": template.content_hash,
                    "tenant_code": tenant_code,
                    "demo_users": with_demo_users,
                },
            )
        )
        db.commit()
        logger.info(
            "seed.completed",
            tenant_code=tenant_code,
            template=f"{template.template_code}@{template.version}",
        )


def _seed_template(db: Session, template_code: str, template_version: str) -> QuestionTemplateVersion:
    path = TEMPLATE_ROOT / template_code / f"{template_version}.json"
    if not path.is_file():
        raise SystemExit(f"Template file not found: {path}")
    content_text = path.read_text(encoding="utf-8")
    content = json.loads(content_text)
    content_hash = _sha256(json.dumps(content, sort_keys=True, ensure_ascii=False))
    existing = db.execute(
        text("SELECT id FROM question_template_versions WHERE template_code = :code AND version = :version"),
        {"code": template_code, "version": template_version},
    ).scalar_one_or_none()
    if existing is not None:
        current = db.get(QuestionTemplateVersion, existing)
        if current is None:
            raise SystemExit(f"Template row {existing} disappeared during seeding")
        return current
    row = QuestionTemplateVersion(
        template_code=template_code,
        version=template_version,
        content_json=content,
        content_hash=content_hash,
        status="PUBLISHED",
        published_at=datetime.now(UTC),
    )
    db.add(row)
    db.flush()
    return row


def _seed_user(
    db: Session,
    tenant: Tenant,
    references: ReferenceRepository,
    definition: dict[str, object],
) -> None:
    subject = str(definition["subject"])
    user = references.user_by_external_identity("local", subject)
    settings = get_settings()
    auth = AuthService(settings, references)
    if user is None:
        user = User(
            external_issuer="local",
            external_subject=subject,
            display_name=str(definition["display_name"]),
            password_hash=auth.hash_password(str(definition["password"])),
        )
        db.add(user)
        db.flush()
    # RLS: membership rows are tenant-owned, so set the tenant for this session.
    db.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant.id)},
    )
    membership = references.active_membership(tenant_id=tenant.id, user_id=user.id)
    if membership is None:
        membership = TenantMembership(
            tenant_id=tenant.id,
            user_id=user.id,
            status=MembershipStatus.ACTIVE.value,
        )
        db.add(membership)
        db.flush()
    existing_roles = references.roles_for_membership(tenant.id, membership.id)
    for role in definition["roles"]:  # type: ignore[union-attr]
        if role.value in existing_roles:
            continue
        db.add(
            MembershipRoleAssignment(
                tenant_id=tenant.id,
                membership_id=membership.id,
                role_code=role.value,
                granted_by=user.id,
            )
        )
    existing_scopes = {
        (row.scope_type, row.scope_code) for row in references.scopes_for_membership(tenant.id, membership.id)
    }
    for scope_type, scope_code in definition["scopes"]:  # type: ignore[union-attr]
        if (scope_type.value, scope_code) in existing_scopes:
            continue
        db.add(
            MembershipScope(
                tenant_id=tenant.id,
                membership_id=membership.id,
                scope_type=scope_type.value,
                scope_code=scope_code,
            )
        )
    db.flush()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Seed tenant, users, roles and template")
    parser.add_argument("--tenant-code", required=True)
    parser.add_argument("--template-code", default="hospital_roster_general")
    parser.add_argument("--template-version", default="1.0.0")
    parser.add_argument("--with-demo-users", action="store_true")
    args = parser.parse_args(argv)
    configure_logging("INFO", json_output=False)
    seed(
        tenant_code=args.tenant_code,
        template_code=args.template_code,
        template_version=args.template_version,
        with_demo_users=args.with_demo_users,
    )


if __name__ == "__main__":  # pragma: no cover
    main()
