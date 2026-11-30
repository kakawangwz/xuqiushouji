"""Conflict persistence, preserving both versions and their evidence."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from roster_agent.infrastructure.db.models.conflict import Conflict, ConflictRequirement
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class ConflictRepository(BaseRepository[Conflict]):
    model = Conflict

    def list_for_session(
        self,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        statuses: tuple[str, ...] | None = None,
        impact_levels: tuple[str, ...] | None = None,
    ) -> list[Conflict]:
        stmt = select(Conflict).where(Conflict.tenant_id == tenant_id, Conflict.session_id == session_id)
        if statuses:
            stmt = stmt.where(Conflict.status.in_(statuses))
        if impact_levels:
            stmt = stmt.where(Conflict.impact_level.in_(impact_levels))
        stmt = stmt.order_by(Conflict.created_at)
        return list(self.session.execute(stmt).scalars())

    def open_conflicts(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> list[Conflict]:
        return self.list_for_session(tenant_id, session_id, statuses=("OPEN",))

    def links_for(self, tenant_id: uuid.UUID, conflict_id: uuid.UUID) -> list[ConflictRequirement]:
        stmt = select(ConflictRequirement).where(
            ConflictRequirement.tenant_id == tenant_id,
            ConflictRequirement.conflict_id == conflict_id,
        )
        return list(self.session.execute(stmt).scalars())

    def add_link(self, link: ConflictRequirement) -> ConflictRequirement:
        self.session.add(link)
        self.session.flush()
        return link

    def existing_open_with_rule(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, rule_code: str, other_ids: frozenset[str]
    ) -> bool:
        """Dedupe: same rule already open for the same participant set."""
        for conflict in self.open_conflicts(tenant_id, session_id):
            if conflict.rule_code != rule_code:
                continue
            links = self.links_for(tenant_id, conflict.id)
            participant_ids = frozenset(str(link.requirement_id) for link in links)
            if other_ids and other_ids.issubset(participant_ids):
                return True
        return False
