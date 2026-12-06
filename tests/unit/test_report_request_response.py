from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from roster_agent.application.services.report_service import ReportService


def test_failed_report_request_exposes_error_code() -> None:
    request_id = uuid4()
    session_id = uuid4()
    row = SimpleNamespace(
        id=request_id,
        session_id=session_id,
        report_type="STAGE",
        status="FAILED",
        error_code="InvalidStateTransition",
        requested_after_input_seq=3,
        created_at=datetime.now(UTC),
    )

    response = ReportService._request_response(row)

    assert response.report_request_id == str(request_id)
    assert response.session_id == str(session_id)
    assert response.status == "FAILED"
    assert response.error_code == "InvalidStateTransition"
