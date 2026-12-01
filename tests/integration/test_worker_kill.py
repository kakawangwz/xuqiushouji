"""Integration: a really killed worker is rolled back and fenced off (V8 step 3).

A child process mirrors ``drain_session``: it commits the lease first, flushes
the whole message unit of work, then blocks at the final fencing check.  The
parent kills it, proves nothing was committed, waits for the lease to expire,
recovers with a higher ``fencing_token`` and processes the same message exactly
once.  The stale token can no longer commit.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

from roster_agent.application.container import build_services
from roster_agent.application.ports import NullDispatcher
from roster_agent.application.services.agent_orchestrator import ProcessStatus
from roster_agent.application.services.session_lease import LeaseHandle
from roster_agent.config.settings import get_settings
from roster_agent.domain.enums import MessageProcessingStatus, ScenarioType
from roster_agent.domain.errors import SequenceBlocked
from roster_agent.infrastructure.auth.service import AuthService
from roster_agent.infrastructure.db.repositories.reference_repository import ReferenceRepository
from roster_agent.infrastructure.db.session_factory import (
    get_session_factory,
    session_scope,
)
from roster_agent.infrastructure.llm.providers.mock import MockProvider

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
HELPER = Path(__file__).resolve().parent / "helpers" / "_killed_worker.py"
LEASE_TTL_SECONDS = 5
MESSAGE = "普通病区夜班至少 3 个护士。"


@pytest.fixture(scope="module")
def principal_bundle():
    settings = get_settings()
    db = get_session_factory()()
    try:
        auth = AuthService(settings, ReferenceRepository(db))
        try:
            token, _ = auth.login_local("wang.nurse", "Pilot-Ward-2026!")
        except Exception as exc:
            pytest.skip(f"integration DB/seed unavailable: {exc}")
        identity = auth.identity_from_token(token)
        db.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(identity.tenant_id)},
        )
        principal = auth.principal_for(identity)
        db.commit()
    finally:
        db.close()
    return settings, principal


def _services(db, settings, *, with_orchestrator: bool = False):
    return build_services(
        db,
        settings=settings,
        dispatcher=NullDispatcher(),
        llm_provider=MockProvider(),
        with_orchestrator=with_orchestrator,
    )


def _wait_for_ready(
    process: subprocess.Popen[str], ready_file: Path, *, timeout: float = 60.0
) -> None:
    deadline = time.monotonic() + timeout
    while not ready_file.exists():
        if process.poll() is not None:
            out, err = process.communicate(timeout=10)
            pytest.fail(
                f"worker exited before the pre-commit point (code={process.returncode})\n"
                f"stdout:\n{out}\nstderr:\n{err}"
            )
        if time.monotonic() > deadline:
            process.kill()
            out, err = process.communicate(timeout=10)
            pytest.fail(f"worker never reached the pre-commit point\nstdout:\n{out}\nstderr:\n{err}")
        time.sleep(0.05)


def test_killed_worker_rolls_back_and_new_fence_processes_exactly_once(
    principal_bundle, tmp_path
) -> None:
    settings, principal = principal_bundle
    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        created = services.session_service.create(
            principal,
            title=f"kill-test-{uuid.uuid4().hex[:8]}",
            template_code="hospital_roster_general",
            scenario_type=ScenarioType.NEW_SYSTEM,
            declared_business_role="WARD_NURSE_MANAGER",
            scope={"org_unit_labels": ["普通病区"]},
            idempotency_key=str(uuid.uuid4()),
        )
        session_id = uuid.UUID(created.session_id)
        accepted, _ = services.message_service.send(
            principal,
            session_id,
            content=MESSAGE,
            idempotency_key=str(uuid.uuid4()),
        )
    message_id = uuid.UUID(accepted.message_id)

    ready_file = tmp_path / "worker-ready.txt"
    env = os.environ.copy()
    env.update(
        {
            "KILL_TEST_TENANT_ID": str(principal.tenant_id),
            "KILL_TEST_SESSION_ID": str(session_id),
            "KILL_TEST_READY_FILE": str(ready_file),
            "KILL_TEST_LEASE_TTL": str(LEASE_TTL_SECONDS),
            "LLM_PROVIDER": "mock",
            "APP_ENV": "test",
        }
    )
    process = subprocess.Popen(
        [sys.executable, str(HELPER)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        _wait_for_ready(process, ready_file)
        process.kill()
        process.wait(timeout=10)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)

    # The killed transaction must have rolled back completely; the lease must
    # have survived because it was committed before processing started.
    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        message = services.messages.get(principal.tenant_id, message_id)
        assert message is not None
        assert message.processing_status == MessageProcessingStatus.QUEUED.value
        assert services.analyses.history_for_message(principal.tenant_id, message_id) == []
        assert services.requirements.list_for_session(principal.tenant_id, session_id) == []
        session = services.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        # The sequence starts at 1; the killed transaction must not advance it.
        assert session.next_process_input_seq == 1
        lease_token = db.execute(
            text(
                "SELECT fencing_token FROM session_processing_leases "
                "WHERE tenant_id = :tenant_id AND session_id = :session_id"
            ),
            {"tenant_id": str(principal.tenant_id), "session_id": str(session_id)},
        ).scalar_one()
        assert lease_token == 1, "the committed lease must survive the killed process"

    # Wait for the lease to expire, then a new worker steals it with a higher fence.
    handle: LeaseHandle | None = None
    deadline = time.monotonic() + 30
    while handle is None:
        with session_scope(principal.tenant_id) as db:
            handle = _services(db, settings).lease_service.acquire(
                principal.tenant_id, session_id, ttl_seconds=60
            )
        if handle is not None:
            break
        if time.monotonic() > deadline:
            pytest.fail("the lease never expired after the worker was killed")
        time.sleep(0.25)
    assert handle.fencing_token == 2

    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        stale = LeaseHandle(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            owner="killed-worker",
            fencing_token=handle.fencing_token - 1,
            lease_until=handle.lease_until,
        )
        with pytest.raises(SequenceBlocked):
            services.lease_service.ensure_still_held(stale)
        services.lease_service.ensure_still_held(handle)

    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings, with_orchestrator=True)
        assert services.orchestrator is not None
        outcome = services.orchestrator.process_message(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            message_id=message_id,
            handle=handle,
        )
        services.lease_service.release(handle)
    assert outcome.status is ProcessStatus.COMPLETED

    # Exactly one copy of every business row, and the sequence advanced once.
    with session_scope(principal.tenant_id) as db:
        services = _services(db, settings)
        requirements = services.requirements.list_for_session(principal.tenant_id, session_id)
        assert len(requirements) == 1
        assert requirements[0].current_version == 1
        analyses = services.analyses.history_for_message(principal.tenant_id, message_id)
        assert len(analyses) == 1
        assert analyses[0].analysis_status == "SUCCEEDED"
        message = services.messages.get(principal.tenant_id, message_id)
        assert message is not None
        assert message.processing_status == MessageProcessingStatus.COMPLETED.value
        session = services.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        assert session.next_process_input_seq == 2
        assistant_count = db.execute(
            text(
                "SELECT count(*) FROM messages "
                "WHERE tenant_id = :tenant_id AND session_id = :session_id "
                "AND sender_type = 'ASSISTANT'"
            ),
            {"tenant_id": str(principal.tenant_id), "session_id": str(session_id)},
        ).scalar_one()
        assert assistant_count == 1
