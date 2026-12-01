"""Persistence for emergency access requests (T159)."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from roster_agent.infrastructure.db.models.emergency import EmergencyAccessRequest


class EmergencyAccessRepository:
    def __init__(self, session) -> None:
        self.session = session

    def add(self, row: EmergencyAccessRequest) -> EmergencyAccessRequest:
        self.session.add(row)
        self.session.flush()
        return row

    def get(
        self, tenant_id: uuid.UUID, request_id: uuid.UUID
    ) -> EmergencyAccessRequest | None:
        stmt = select(EmergencyAccessRequest).where(
            EmergencyAccessRequest.tenant_id == tenant_id,
            EmergencyAccessRequest.id == request_id,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def lock(
        self, tenant_id: uuid.UUID, request_id: uuid.UUID
    ) -> EmergencyAccessRequest | None:
        stmt = (
            select(EmergencyAccessRequest)
            .where(
                EmergencyAccessRequest.tenant_id == tenant_id,
                EmergencyAccessRequest.id == request_id,
            )
            .with_for_update()
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def by_idempotency(
        self,
        tenant_id: uuid.UUID,
        requested_by: uuid.UUID,
        idempotency_key: str,
    ) -> EmergencyAccessRequest | None:
        stmt = select(EmergencyAccessRequest).where(
            EmergencyAccessRequest.tenant_id == tenant_id,
            EmergencyAccessRequest.requested_by == requested_by,
            EmergencyAccessRequest.idempotency_key == idempotency_key,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_for_tenant(self, tenant_id: uuid.UUID) -> list[EmergencyAccessRequest]:
        stmt = (
            select(EmergencyAccessRequest)
            .where(EmergencyAccessRequest.tenant_id == tenant_id)
            .order_by(EmergencyAccessRequest.created_at.desc())
        )
        return list(self.session.execute(stmt).scalars())
