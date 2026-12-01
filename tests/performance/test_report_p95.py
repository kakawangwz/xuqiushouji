"""Performance: report generation P95 must stay under the SC-010 30s target."""

from __future__ import annotations

import math
import time
import uuid

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.domain.enums import ReportType
from roster_agent.infrastructure.db.session_factory import read_scope

pytestmark = [pytest.mark.performance, pytest.mark.integration]

MESSAGE = "普通病区夜班至少 3 个护士；连续夜班不超过 3 天，休息至少 11 小时。"
REPORT_SAMPLES = 10
P95_LIMIT_MS = 30_000.0


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _generate(settings, principal, session_id):
    with read_scope(principal.tenant_id, isolation="REPEATABLE READ") as db:
        svc = services(db, settings)
        request = svc.report_service.request(
            principal,
            session_id,
            report_type=ReportType.STAGE,
            requested_after_input_seq=None,
            idempotency_key=str(uuid.uuid4()),
        )
        started = time.perf_counter()
        snapshot = svc.report_service.generate(
            principal.tenant_id, uuid.UUID(request.report_request_id)
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        db.commit()
    return snapshot, elapsed_ms


def test_report_generation_p95(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    durations: list[float] = []
    for _ in range(REPORT_SAMPLES):
        snapshot, elapsed_ms = _generate(settings, principal, session_id)
        assert snapshot.report_version >= 1
        durations.append(elapsed_ms)

    ordered = sorted(durations)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    p95 = ordered[index]
    assert p95 <= P95_LIMIT_MS, (
        f"report generation P95 {p95:.1f}ms exceeds {P95_LIMIT_MS / 1000:.0f}s "
        f"(samples={REPORT_SAMPLES})"
    )
