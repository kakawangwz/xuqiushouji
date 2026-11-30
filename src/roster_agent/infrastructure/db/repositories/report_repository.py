"""Report request and immutable snapshot persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from roster_agent.infrastructure.db.models.report import ReportRequest, ReportSnapshot
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class ReportRepository(BaseRepository[ReportRequest]):
    model = ReportRequest

    def request_by_idempotency(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, key: str
    ) -> ReportRequest | None:
        stmt = select(ReportRequest).where(
            ReportRequest.tenant_id == tenant_id,
            ReportRequest.session_id == session_id,
            ReportRequest.idempotency_key == key,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def add_request(self, request: ReportRequest) -> ReportRequest:
        self.session.add(request)
        self.session.flush()
        return request

    def snapshot(self, tenant_id: uuid.UUID, snapshot_id: uuid.UUID) -> ReportSnapshot | None:
        stmt = select(ReportSnapshot).where(
            ReportSnapshot.tenant_id == tenant_id, ReportSnapshot.id == snapshot_id
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def next_report_version(self, tenant_id: uuid.UUID, session_id: uuid.UUID, report_type: str) -> int:
        stmt = select(func.max(ReportSnapshot.report_version)).where(
            ReportSnapshot.tenant_id == tenant_id,
            ReportSnapshot.session_id == session_id,
            ReportSnapshot.report_type == report_type,
        )
        current = self.session.execute(stmt).scalar_one_or_none()
        return (current or 0) + 1

    def latest_snapshot(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, report_type: str | None = None
    ) -> ReportSnapshot | None:
        stmt = select(ReportSnapshot).where(
            ReportSnapshot.tenant_id == tenant_id,
            ReportSnapshot.session_id == session_id,
        )
        if report_type:
            stmt = stmt.where(ReportSnapshot.report_type == report_type)
        stmt = stmt.order_by(ReportSnapshot.created_at.desc()).limit(1)
        return self.session.execute(stmt).scalar_one_or_none()

    def snapshots_for_session(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> list[ReportSnapshot]:
        stmt = (
            select(ReportSnapshot)
            .where(
                ReportSnapshot.tenant_id == tenant_id,
                ReportSnapshot.session_id == session_id,
            )
            .order_by(ReportSnapshot.report_type, ReportSnapshot.report_version)
        )
        return list(self.session.execute(stmt).scalars())

    def add_snapshot(self, snapshot: ReportSnapshot) -> ReportSnapshot:
        self.session.add(snapshot)
        self.session.flush()
        return snapshot
