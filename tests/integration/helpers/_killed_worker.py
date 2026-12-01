"""Child process for ``test_worker_kill`` (quickstart V8 step 3).

Mirrors ``apps/worker/tasks/drain_session.py``: the lease is acquired in its own
committed transaction, then one message is processed.  The final fencing check
is replaced with a block so the parent can kill the process *after every
business row is flushed but before the unit of work commits*.  That proves the
database rolls the whole transaction back while the lease survives.
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.application.services.session_lease import (
    LeaseHandle,
    SessionLeaseService,
)
from roster_agent.config.settings import get_settings
from roster_agent.infrastructure.db.repositories.job_repository import LeaseRepository
from roster_agent.infrastructure.db.session_factory import session_scope


class BlockingLeaseService(SessionLeaseService):
    """Signals the parent at the pre-commit fence, then waits to be killed."""

    def __init__(self, leases: LeaseRepository, ready_file: Path) -> None:
        super().__init__(leases)
        self._ready_file = ready_file

    def ensure_still_held(self, handle: LeaseHandle) -> None:
        self._ready_file.write_text(str(handle.fencing_token), encoding="utf-8")
        time.sleep(600)


def main() -> int:
    tenant_id = uuid.UUID(os.environ["KILL_TEST_TENANT_ID"])
    session_id = uuid.UUID(os.environ["KILL_TEST_SESSION_ID"])
    ready_file = Path(os.environ["KILL_TEST_READY_FILE"])
    lease_ttl = int(os.environ["KILL_TEST_LEASE_TTL"])
    settings = get_settings()

    with session_scope(tenant_id) as db:
        services = build_services(
            db, settings=settings, dispatcher=NullDispatcher(), with_orchestrator=True
        )
        handle = services.lease_service.acquire(tenant_id, session_id, ttl_seconds=lease_ttl)
        if handle is None:
            return 2

    with session_scope(tenant_id) as db:
        services = build_services(
            db, settings=settings, dispatcher=NullDispatcher(), with_orchestrator=True
        )
        orchestrator = services.orchestrator
        if orchestrator is None:
            return 2
        orchestrator.lease = BlockingLeaseService(orchestrator.lease.leases, ready_file)
        session = services.sessions.get(tenant_id, session_id)
        if session is None:
            return 2
        message = services.messages.next_user_message_for_processing(
            tenant_id, session_id, session.next_process_input_seq
        )
        if message is None:
            return 2
        orchestrator.process_message(
            tenant_id=tenant_id,
            session_id=session_id,
            message_id=message.id,
            handle=handle,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
