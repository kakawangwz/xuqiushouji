"""Integration: deterministic conflict create/resolve and follow-up creation (US5)."""

from __future__ import annotations

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    send_message,
    services,
)

from roster_agent.application.dto.api_models import ResolveConflictRequest
from roster_agent.domain.enums import ConflictStatus
from roster_agent.domain.text import locate_span
from roster_agent.infrastructure.db.models.analysis import ExtractedField, MessageAnalysis
from roster_agent.infrastructure.db.session_factory import session_scope

pytestmark = pytest.mark.integration

CONTENTS = ["普通病区夜班至少 2 个护士。", "普通病区夜班至少 3 个护士。"]


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _capture_minimum_staff(svc, tenant_id, session, message, value: int):
    analysis = MessageAnalysis(
        tenant_id=tenant_id,
        message_id=message.id,
        attempt_no=1,
        analysis_status="SUCCEEDED",
        schema_version="1.0",
        primary_intent="ADD_REQUIREMENT",
        secondary_intents_json=[],
        proposal_json={},
        model_provider="mock",
        model_name="mock-roster-model-v1",
        prompt_version="v1.0.0",
        prompt_hash="integration-test",
        base_session_revision=session.revision,
    )
    svc.analyses.add(analysis)
    raw_text = f"{value} 个护士"
    located = locate_span(message.content_redacted, raw_text)
    if located is None:
        raise AssertionError("test fixture span must be locatable")
    start, end = located
    field = ExtractedField(
        tenant_id=tenant_id,
        analysis_id=analysis.id,
        dimension_code="STAFFING_COVERAGE",
        field_code="minimum_staff",
        raw_text=raw_text,
        raw_value_json=value,
        normalized_value_json=value,
        value_type="INTEGER",
        unit_code="PERSON_PER_SHIFT",
        scope_json={"org_unit_code": "WARD_GENERAL"},
        constraint_type="HARD",
        confidence_level="HIGH",
        field_status="TO_CONFIRM",
        source_start_utf16=start,
        source_end_utf16=end,
    )
    svc.analyses.session.add(field)
    svc.analyses.session.flush()
    return svc.requirement_service.capture_dimension(
        session=session, message=message, analysis=analysis, fields=[field]
    )


def test_conflict_detected_resolved_and_follow_up_created(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_one_id = send_message(settings, principal, session_id, CONTENTS[0])
    message_two_id = send_message(settings, principal, session_id, CONTENTS[1])

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        message_one = svc.messages.get(principal.tenant_id, message_one_id)
        message_two = svc.messages.get(principal.tenant_id, message_two_id)
        assert session is not None and message_one is not None and message_two is not None

        first = _capture_minimum_staff(svc, principal.tenant_id, session, message_one, 2)
        original_status = first.status
        # Keep the first requirement inactive while capturing the second so the
        # overlap heuristic does not merge them; the conflict then compares both.
        first.status = "DEFERRED"
        svc.requirements.session.flush()
        second = _capture_minimum_staff(svc, principal.tenant_id, session, message_two, 3)
        first.status = original_status
        svc.requirements.session.flush()
        assert first.id != second.id

        conflicts = svc.conflict_service.detect_for_session(
            session, changed_requirement_ids={second.id}
        )
        db.flush()
        assert conflicts, "two HARD values in the same scope must conflict"
        conflict = conflicts[0]
        assert conflict.status == ConflictStatus.OPEN.value
        assert conflict.rule_code == "R1_VALUE_CONFLICT_HARD"
        assert conflict.impact_level == "HIGH"
        assert svc.requirements.get(principal.tenant_id, first.id).status == "CONFLICT"
        assert svc.requirements.get(principal.tenant_id, second.id).status == "CONFLICT"

        follow_up = svc.follow_up_service.ensure_authority_follow_up(
            session, svc.requirements.get(principal.tenant_id, second.id)
        )
        assert follow_up is not None
        assert follow_up.follow_up_type == "AUTHORITY_SOURCE"
        assert follow_up.status == "OPEN"

        resolved = svc.conflict_service.resolve(
            principal,
            conflict.id,
            ResolveConflictRequest(
                resolution_summary="以值班护士长确认的 2 人为准",
                resulting_requirement_ids=[str(first.id), str(second.id)],
                expected_versions={str(first.id): 1, str(second.id): 1},
            ),
        )
        assert resolved.status == ConflictStatus.RESOLVED
        assert svc.requirements.get(principal.tenant_id, first.id).status == "TO_CONFIRM"
        assert svc.requirements.get(principal.tenant_id, second.id).status == "TO_CONFIRM"
