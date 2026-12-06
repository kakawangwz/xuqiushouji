from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest

from roster_agent.application.services.intent_inspection_service import IntentInspectionService
from roster_agent.domain.errors import ResourceNotFound

TENANT = uuid4()
SESSION = uuid4()
MESSAGE = uuid4()


class FakeMessages:
    def __init__(self, message: Any | None) -> None:
        self.message = message

    def get(self, tenant_id: Any, message_id: Any) -> Any | None:
        return self.message if message_id == MESSAGE else None


class FakeSessions:
    def get(self, tenant_id: Any, session_id: Any) -> Any | None:
        return SimpleNamespace(id=session_id)


class FakeAuthz:
    def __init__(self) -> None:
        self.calls: list[Any] = []

    def ensure_can_read(self, principal: Any, session: Any) -> None:
        self.calls.append(session)


class FakeAnalyses:
    def __init__(self, history: list[Any], fields: list[Any]) -> None:
        self.history = history
        self.fields = fields

    def history_for_message(self, tenant_id: Any, message_id: Any) -> list[Any]:
        return self.history

    def fields_for(self, tenant_id: Any, analysis_id: Any) -> list[Any]:
        return self.fields


def _analysis(attempt: int, status: str = "SUCCEEDED") -> Any:
    return SimpleNamespace(
        id=uuid4(),
        message_id=MESSAGE,
        attempt_no=attempt,
        analysis_status=status,
        schema_version="1.0",
        primary_intent="ADD_REQUIREMENT",
        secondary_intents_json=[],
        proposal_json={
            "ambiguities": [
                {"dimension": "STAFFING_COVERAGE", "field_code": "minimum_staff", "reason": "单位不明确"}
            ],
            "risk_flags": ["NO_REQUIREMENT_CONTENT"],
        },
        model_provider="mock",
        model_name="mock-roster-model-v1",
        prompt_version="v1.3.0",
        created_at=datetime.now(UTC),
    )


def _field() -> Any:
    return SimpleNamespace(
        id=uuid4(),
        dimension_code="STAFFING_COVERAGE",
        field_code="minimum_staff",
        raw_text="至少 3 个护士",
        raw_value_json=3,
        normalized_value_json=3,
        value_type="NUMBER",
        unit_code=None,
        scope_json={},
        constraint_type="HARD",
        confidence_level="HIGH",
        field_status="RECORDED",
        source_start_utf16=0,
        source_end_utf16=5,
    )


def _service(history: list[Any], fields: list[Any]) -> tuple[IntentInspectionService, FakeAuthz]:
    authz = FakeAuthz()
    service = IntentInspectionService(
        analyses=cast(Any, FakeAnalyses(history, fields)),
        messages=cast(Any, FakeMessages(SimpleNamespace(session_id=SESSION))),
        sessions=cast(Any, FakeSessions()),
        authz=cast(Any, authz),
    )
    return service, authz


def test_returns_current_attempt_and_mapped_fields() -> None:
    service, authz = _service([_analysis(1)], [_field()])

    response = service.get(SimpleNamespace(tenant_id=TENANT), MESSAGE)

    assert response.message_id == str(MESSAGE)
    assert response.current is not None
    assert response.current.primary_intent == "ADD_REQUIREMENT"
    assert response.current.dimensions == ["STAFFING_COVERAGE"]
    field = response.current.fields[0]
    assert field.field_code == "minimum_staff"
    assert field.dimension_label == "人员配置/覆盖需求"
    assert field.label_zh
    assert field.display_value == "3"
    assert field.source_start_utf16 == 0
    assert response.current.ambiguities[0].reason == "单位不明确"
    assert response.current.risk_flags == ["NO_REQUIREMENT_CONTENT"]
    assert authz.calls


def test_current_prefers_last_succeeded_attempt() -> None:
    failed = _analysis(1, "FAILED")
    succeeded_one = _analysis(2, "SUCCEEDED")
    succeeded_two = _analysis(3, "SUCCEEDED")
    service, _ = _service([failed, succeeded_one, succeeded_two], [])

    response = service.get(SimpleNamespace(tenant_id=TENANT), MESSAGE)

    assert response.current is not None
    assert response.current.analysis_id == str(succeeded_two.id)
    assert len(response.history) == 3


def test_current_uses_last_failed_attempt_when_none_succeeded() -> None:
    failed_one = _analysis(1, "FAILED")
    failed_two = _analysis(2, "FAILED")
    service, _ = _service([failed_one, failed_two], [])

    response = service.get(SimpleNamespace(tenant_id=TENANT), MESSAGE)

    assert response.current is not None
    assert response.current.analysis_id == str(failed_two.id)


def test_unknown_message_is_not_found() -> None:
    service, _ = _service([], [])

    with pytest.raises(ResourceNotFound):
        service.get(SimpleNamespace(tenant_id=TENANT), uuid4())
