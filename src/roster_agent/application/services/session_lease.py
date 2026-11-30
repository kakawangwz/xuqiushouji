"""Session lease + fencing token primitives (research D-04).

Only one worker may process a session at a time.  Before committing results a
worker must prove it still holds the current ``fencing_token``; a stale worker's
write is discarded rather than merged.
"""

from __future__ import annotations

import socket
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from roster_agent.domain.errors import SequenceBlocked
from roster_agent.infrastructure.db.models.job import SessionProcessingLease
from roster_agent.infrastructure.db.repositories.job_repository import LeaseRepository


@dataclass(frozen=True, slots=True)
class LeaseHandle:
    tenant_id: uuid.UUID
    session_id: uuid.UUID
    owner: str
    fencing_token: int
    lease_until: datetime


class SessionLeaseService:
    def __init__(self, leases: LeaseRepository, *, owner: str | None = None) -> None:
        self.leases = leases
        self.owner = owner or f"{socket.gethostname()}:{uuid.uuid4().hex[:8]}"

    def acquire(self, tenant_id: uuid.UUID, session_id: uuid.UUID, *, ttl_seconds: int) -> LeaseHandle | None:
        now = datetime.now(UTC)
        lease: SessionProcessingLease | None = self.leases.acquire(
            tenant_id, session_id, self.owner, now=now, until=now + timedelta(seconds=ttl_seconds)
        )
        if lease is None:
            return None
        return LeaseHandle(
            tenant_id=tenant_id,
            session_id=session_id,
            owner=lease.lease_owner,
            fencing_token=lease.fencing_token,
            lease_until=lease.lease_until,
        )

    def ensure_still_held(self, handle: LeaseHandle) -> None:
        now = datetime.now(UTC)
        if not self.leases.is_valid(handle.tenant_id, handle.session_id, handle.fencing_token, now):
            raise SequenceBlocked(
                "Session lease was lost; results from this worker must be discarded",
                details={"session_id": str(handle.session_id)},
            )

    def release(self, handle: LeaseHandle) -> None:
        self.leases.release(handle.tenant_id, handle.session_id, handle.fencing_token, now=datetime.now(UTC))
