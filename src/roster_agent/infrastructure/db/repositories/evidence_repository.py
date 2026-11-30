"""Evidence and follow-up persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from roster_agent.infrastructure.db.models.evidence import Evidence, FollowUp
from roster_agent.infrastructure.db.models.requirement import Requirement
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class EvidenceRepository(BaseRepository[Evidence]):
    model = Evidence

    def list_for_requirement(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> list[Evidence]:
        stmt = (
            select(Evidence)
            .where(
                Evidence.tenant_id == tenant_id,
                Evidence.requirement_id == requirement_id,
            )
            .order_by(Evidence.created_at)
        )
        return list(self.session.execute(stmt).scalars())

    def add(self, entity: Evidence) -> Evidence:  # type: ignore[override]
        self.session.add(entity)
        self.session.flush()
        return entity

    def has_confirmation_evidence(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID, version_no: int
    ) -> bool:
        stmt = select(Evidence.id).where(
            Evidence.tenant_id == tenant_id,
            Evidence.requirement_id == requirement_id,
            Evidence.requirement_version_no == version_no,
            Evidence.evidence_type == "USER_CONFIRMATION",
            Evidence.actor_user_id.is_not(None),
        )
        return self.session.execute(stmt).first() is not None


class FollowUpRepository(BaseRepository[FollowUp]):
    model = FollowUp

    def list_for_requirement(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> list[FollowUp]:
        stmt = select(FollowUp).where(
            FollowUp.tenant_id == tenant_id, FollowUp.requirement_id == requirement_id
        )
        return list(self.session.execute(stmt).scalars())

    def list_for_session(
        self,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        statuses: tuple[str, ...] | None = None,
    ) -> list[FollowUp]:
        stmt = (
            select(FollowUp)
            .join(
                Requirement,
                (Requirement.tenant_id == FollowUp.tenant_id) & (Requirement.id == FollowUp.requirement_id),
            )
            .where(Requirement.tenant_id == tenant_id, Requirement.session_id == session_id)
        )
        if statuses:
            stmt = stmt.where(FollowUp.status.in_(statuses))
        stmt = stmt.order_by(FollowUp.created_at)
        return list(self.session.execute(stmt).scalars())

    def open_for_requirement(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> list[FollowUp]:
        stmt = select(FollowUp).where(
            FollowUp.tenant_id == tenant_id,
            FollowUp.requirement_id == requirement_id,
            FollowUp.status == "OPEN",
        )
        return list(self.session.execute(stmt).scalars())
