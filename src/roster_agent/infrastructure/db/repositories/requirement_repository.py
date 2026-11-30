"""Requirement aggregate persistence (projection + append-only versions)."""

from __future__ import annotations

import uuid

from sqlalchemy import Integer, func, select

from roster_agent.infrastructure.db.models.requirement import (
    AuthorityVerification,
    Requirement,
    RequirementConfirmation,
    RequirementFieldValue,
    RequirementStatusHistory,
    RequirementVersion,
)
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class RequirementRepository(BaseRepository[Requirement]):
    model = Requirement

    def lock(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> Requirement | None:
        stmt = (
            select(Requirement)
            .where(Requirement.tenant_id == tenant_id, Requirement.id == requirement_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def next_display_no(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> str:
        # Numeric max over the suffix, so REQ-1000 sorts after REQ-999.
        stmt = select(func.max(func.cast(func.substring(Requirement.display_no, 5), Integer))).where(
            Requirement.tenant_id == tenant_id,
            Requirement.session_id == session_id,
        )
        current = self.session.execute(stmt).scalar_one_or_none()
        return f"REQ-{(current or 0) + 1:03d}"

    def list_for_session(
        self,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        statuses: tuple[str, ...] | None = None,
        authority_statuses: tuple[str, ...] | None = None,
        dimensions: tuple[str, ...] | None = None,
        requirement_types: tuple[str, ...] | None = None,
        include_withdrawn: bool = True,
    ) -> list[Requirement]:
        stmt = select(Requirement).where(
            Requirement.tenant_id == tenant_id, Requirement.session_id == session_id
        )
        if statuses:
            stmt = stmt.where(Requirement.status.in_(statuses))
        elif not include_withdrawn:
            stmt = stmt.where(Requirement.status != "WITHDRAWN")
        if authority_statuses:
            stmt = stmt.where(Requirement.authority_status.in_(authority_statuses))
        if dimensions:
            stmt = stmt.where(Requirement.dimension_code.in_(dimensions))
        if requirement_types:
            stmt = stmt.where(Requirement.requirement_type.in_(requirement_types))
        stmt = stmt.order_by(Requirement.display_no.asc())
        return list(self.session.execute(stmt).scalars())

    def current_version(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> RequirementVersion | None:
        stmt = (
            select(RequirementVersion)
            .where(
                RequirementVersion.tenant_id == tenant_id,
                RequirementVersion.requirement_id == requirement_id,
            )
            .order_by(RequirementVersion.version_no.desc())
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def version(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID, version_no: int
    ) -> RequirementVersion | None:
        stmt = select(RequirementVersion).where(
            RequirementVersion.tenant_id == tenant_id,
            RequirementVersion.requirement_id == requirement_id,
            RequirementVersion.version_no == version_no,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def versions(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> list[RequirementVersion]:
        stmt = (
            select(RequirementVersion)
            .where(
                RequirementVersion.tenant_id == tenant_id,
                RequirementVersion.requirement_id == requirement_id,
            )
            .order_by(RequirementVersion.version_no.desc())
        )
        return list(self.session.execute(stmt).scalars())

    def field_values(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID, version_no: int
    ) -> list[RequirementFieldValue]:
        stmt = (
            select(RequirementFieldValue)
            .where(
                RequirementFieldValue.tenant_id == tenant_id,
                RequirementFieldValue.requirement_id == requirement_id,
                RequirementFieldValue.version_no == version_no,
            )
            .order_by(RequirementFieldValue.field_code, RequirementFieldValue.ordinal)
        )
        return list(self.session.execute(stmt).scalars())

    def status_history(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID
    ) -> list[RequirementStatusHistory]:
        stmt = (
            select(RequirementStatusHistory)
            .where(
                RequirementStatusHistory.tenant_id == tenant_id,
                RequirementStatusHistory.requirement_id == requirement_id,
            )
            .order_by(RequirementStatusHistory.created_at)
        )
        return list(self.session.execute(stmt).scalars())

    def confirmation(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID, version_no: int
    ) -> RequirementConfirmation | None:
        stmt = select(RequirementConfirmation).where(
            RequirementConfirmation.tenant_id == tenant_id,
            RequirementConfirmation.requirement_id == requirement_id,
            RequirementConfirmation.version_no == version_no,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def authority_verifications(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID
    ) -> list[AuthorityVerification]:
        stmt = (
            select(AuthorityVerification)
            .where(
                AuthorityVerification.tenant_id == tenant_id,
                AuthorityVerification.requirement_id == requirement_id,
            )
            .order_by(AuthorityVerification.created_at)
        )
        return list(self.session.execute(stmt).scalars())

    def add_version(self, version: RequirementVersion) -> RequirementVersion:
        self.session.add(version)
        self.session.flush()
        return version

    def add_field_value(self, value: RequirementFieldValue) -> RequirementFieldValue:
        self.session.add(value)
        self.session.flush()
        return value

    def add_status_history(self, row: RequirementStatusHistory) -> RequirementStatusHistory:
        self.session.add(row)
        self.session.flush()
        return row

    def add_confirmation(self, row: RequirementConfirmation) -> RequirementConfirmation:
        self.session.add(row)
        self.session.flush()
        return row

    def add_authority_verification(self, row: AuthorityVerification) -> AuthorityVerification:
        self.session.add(row)
        self.session.flush()
        return row

    def field_values_for_session(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID
    ) -> list[tuple[Requirement, RequirementFieldValue]]:
        """Effective field values used for deterministic conflict detection."""
        stmt = (
            select(Requirement, RequirementFieldValue)
            .join(
                RequirementFieldValue,
                (RequirementFieldValue.tenant_id == Requirement.tenant_id)
                & (RequirementFieldValue.requirement_id == Requirement.id)
                & (RequirementFieldValue.version_no == Requirement.current_version),
            )
            .where(Requirement.tenant_id == tenant_id, Requirement.session_id == session_id)
        )
        return [(row[0], row[1]) for row in self.session.execute(stmt)]

    def snapshot_rows(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> list[Requirement]:
        return self.list_for_session(tenant_id, session_id)

    def count_by_status(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> dict[str, int]:
        stmt = (
            select(Requirement.status, func.count())
            .where(Requirement.tenant_id == tenant_id, Requirement.session_id == session_id)
            .group_by(Requirement.status)
        )
        return dict(self.session.execute(stmt))

    def any_for_session(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> bool:
        stmt = (
            select(func.count())
            .select_from(Requirement)
            .where(Requirement.tenant_id == tenant_id, Requirement.session_id == session_id)
        )
        return bool(self.session.execute(stmt).scalar_one())
