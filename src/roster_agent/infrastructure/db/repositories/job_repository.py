"""Jobs, leases, outbox and session-event persistence."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select

from roster_agent.infrastructure.db.models.job import (
    OutboxEvent,
    ProcessingJob,
    SessionEvent,
    SessionProcessingLease,
)
from roster_agent.infrastructure.db.repositories.base import BaseRepository


class JobRepository(BaseRepository[ProcessingJob]):
    model = ProcessingJob

    def by_message_and_type(
        self, tenant_id: uuid.UUID, message_id: uuid.UUID, job_type: str
    ) -> ProcessingJob | None:
        stmt = select(ProcessingJob).where(
            ProcessingJob.tenant_id == tenant_id,
            ProcessingJob.message_id == message_id,
            ProcessingJob.job_type == job_type,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def due_jobs(self, tenant_id: uuid.UUID, limit: int = 100) -> list[ProcessingJob]:
        stmt = (
            select(ProcessingJob)
            .where(
                ProcessingJob.tenant_id == tenant_id,
                ProcessingJob.status.in_(["QUEUED", "RETRY_WAIT"]),
            )
            .order_by(ProcessingJob.created_at)
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars())

    def add_job(self, job: ProcessingJob) -> ProcessingJob:
        self.session.add(job)
        self.session.flush()
        return job


class LeaseRepository:
    """Row-level lease with a monotonic fencing token."""

    def __init__(self, session) -> None:
        self.session = session

    def _get(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> SessionProcessingLease | None:
        stmt = (
            select(SessionProcessingLease)
            .where(
                SessionProcessingLease.tenant_id == tenant_id,
                SessionProcessingLease.session_id == session_id,
            )
            .with_for_update()
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def acquire(
        self,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        owner: str,
        *,
        now: datetime,
        until: datetime,
    ) -> SessionProcessingLease | None:
        lease = self._get(tenant_id, session_id)
        if lease is None:
            lease = SessionProcessingLease(
                tenant_id=tenant_id,
                session_id=session_id,
                lease_owner=owner,
                lease_until=until,
                fencing_token=1,
            )
            self.session.add(lease)
            self.session.flush()
            return lease
        if lease.lease_until > now:
            # A live lease is held by another worker; do not steal it.
            return None
        lease.lease_owner = owner
        lease.lease_until = until
        lease.fencing_token = lease.fencing_token + 1
        self.session.flush()
        return lease

    def is_valid(self, tenant_id: uuid.UUID, session_id: uuid.UUID, token: int, now: datetime) -> bool:
        stmt = select(SessionProcessingLease).where(
            SessionProcessingLease.tenant_id == tenant_id,
            SessionProcessingLease.session_id == session_id,
        )
        lease = self.session.execute(stmt).scalar_one_or_none()
        return lease is not None and lease.fencing_token == token and lease.lease_until >= now

    def release(self, tenant_id: uuid.UUID, session_id: uuid.UUID, token: int, *, now: datetime) -> None:
        from datetime import timedelta

        lease = self._get(tenant_id, session_id)
        if lease is not None and lease.fencing_token == token:
            lease.lease_until = now - timedelta(seconds=1)
            self.session.flush()


class OutboxRepository:
    def __init__(self, session) -> None:
        self.session = session

    def add(self, event: OutboxEvent) -> OutboxEvent:
        self.session.add(event)
        self.session.flush()
        return event

    def fetch_unpublished(self, *, limit: int = 100) -> list[OutboxEvent]:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(self.session.execute(stmt).scalars())

    def mark_published(self, event: OutboxEvent, when: datetime) -> None:
        event.published_at = when
        self.session.flush()


class SessionEventRepository:
    def __init__(self, session) -> None:
        self.session = session

    def append(self, event: SessionEvent) -> SessionEvent:
        self.session.add(event)
        self.session.flush()
        return event

    def after(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, event_seq: int, limit: int = 500
    ) -> list[SessionEvent]:
        stmt = (
            select(SessionEvent)
            .where(
                SessionEvent.tenant_id == tenant_id,
                SessionEvent.session_id == session_id,
                SessionEvent.event_seq > event_seq,
            )
            .order_by(SessionEvent.event_seq)
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars())

    def latest_seq(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> int:
        stmt = (
            select(SessionEvent.event_seq)
            .where(
                SessionEvent.tenant_id == tenant_id,
                SessionEvent.session_id == session_id,
            )
            .order_by(SessionEvent.event_seq.desc())
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none() or 0
