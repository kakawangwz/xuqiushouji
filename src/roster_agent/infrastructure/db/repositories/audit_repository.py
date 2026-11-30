"""Append-only audit trail and controlled-deletion persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from roster_agent.infrastructure.db.models.audit import AuditEvent, DeletionRequest
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class AuditRepository(BaseRepository[AuditEvent]):
    model = AuditEvent

    def append(self, event: AuditEvent) -> AuditEvent:
        self.session.add(event)
        self.session.flush()
        return event

    def list_for_resource(
        self, tenant_id: uuid.UUID, resource_type: str, resource_id: str
    ) -> list[AuditEvent]:
        stmt = (
            select(AuditEvent)
            .where(
                AuditEvent.tenant_id == tenant_id,
                AuditEvent.resource_type == resource_type,
                AuditEvent.resource_id == resource_id,
            )
            .order_by(AuditEvent.created_at)
        )
        return list(self.session.execute(stmt).scalars())

    def list_recent(self, tenant_id: uuid.UUID, *, limit: int = 200) -> list[AuditEvent]:
        stmt = (
            select(AuditEvent)
            .where(AuditEvent.tenant_id == tenant_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars())


class DeletionRequestRepository(BaseRepository[DeletionRequest]):
    model = DeletionRequest

    def by_idempotency(
        self, tenant_id: uuid.UUID, requested_by: uuid.UUID, key: str
    ) -> DeletionRequest | None:
        stmt = select(DeletionRequest).where(
            DeletionRequest.tenant_id == tenant_id,
            DeletionRequest.requested_by == requested_by,
            DeletionRequest.idempotency_key == key,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def lock(self, tenant_id: uuid.UUID, request_id: uuid.UUID) -> DeletionRequest | None:
        stmt = (
            select(DeletionRequest)
            .where(
                DeletionRequest.tenant_id == tenant_id,
                DeletionRequest.id == request_id,
            )
            .with_for_update()
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_pending(self, tenant_id: uuid.UUID) -> list[DeletionRequest]:
        stmt = (
            select(DeletionRequest)
            .where(
                DeletionRequest.tenant_id == tenant_id,
                DeletionRequest.status == "PENDING_APPROVAL",
            )
            .order_by(DeletionRequest.created_at)
        )
        return list(self.session.execute(stmt).scalars())
