"""Integration: report snapshot immutability, input barrier and versioning (US6)."""

from __future__ import annotations

import uuid

import pytest
from tests.integration.helpers._common import (
    create_session,
    load_principal,
    process_message,
    send_message,
    services,
)

from roster_agent.application.dto.api_models import (
    ConfirmRequirementRequest,
    PatchFieldValue,
    PatchRequirementRequest,
    ResolveConflictRequest,
    UpdateFollowUpRequest,
)
from roster_agent.domain.enums import ReportType, SessionStatus
from roster_agent.infrastructure.db.models.conflict import Conflict
from roster_agent.infrastructure.db.session_factory import read_scope, session_scope

pytestmark = pytest.mark.integration

MESSAGE = "普通病区夜班至少 3 个护士；连续夜班不超过 3 天。"


@pytest.fixture(scope="module")
def principal_bundle():
    return load_principal()


def _generate(settings, principal, session_id: uuid.UUID, *, report_type: ReportType = ReportType.STAGE):
    with read_scope(principal.tenant_id, isolation="REPEATABLE READ") as db:
        svc = services(db, settings)
        request = svc.report_service.request(
            principal,
            session_id,
            report_type=report_type,
            requested_after_input_seq=None,
            idempotency_key=str(uuid.uuid4()),
        )
        snapshot = svc.report_service.generate(principal.tenant_id, uuid.UUID(request.report_request_id))
        db.commit()
    return request, snapshot


def test_report_can_be_generated_from_clarifying(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert session is not None
        session.status = SessionStatus.CLARIFYING.value
        svc.sessions.touch(session)
        db.commit()

    request, snapshot = _generate(settings, principal, session_id)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        report_request = svc.report_service.get_request(principal, uuid.UUID(request.report_request_id))
        session = svc.sessions.get(principal.tenant_id, session_id)
        assert report_request.status == "SUCCEEDED"
        assert report_request.error_code is None
        assert session is not None and session.status == SessionStatus.REPORT_READY.value
        markdown = svc.report_service.markdown(principal, snapshot.id)
        versions = svc.report_service.list_versions(principal, session_id)
        assert markdown.content_md == snapshot.content_md
        assert any(item.report_id == str(snapshot.id) for item in versions)


def test_ready_report_remains_listable_and_markdown_matches_snapshot(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    _request, snapshot = _generate(settings, principal, session_id)

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        versions = svc.report_service.list_versions(principal, session_id)
        markdown = svc.report_service.markdown(principal, snapshot.id)

    assert versions and versions[0].report_id == str(snapshot.id)
    assert versions[0].status == "READY"
    assert markdown.content_md == snapshot.content_md


def test_report_immutability_and_versioning(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    request_one, first = _generate(settings, principal, session_id)
    assert first.report_version == 1
    assert request_one.requested_after_input_seq >= 0
    assert "报告" in first.content_md
    first_hash = first.content_hash

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = svc.requirements.list_for_session(principal.tenant_id, session_id)[0]
        svc.requirement_service.update(
            principal,
            requirement.id,
            PatchRequirementRequest(
                expected_version=requirement.current_version,
                title="普通病区夜班至少 3 个护士（报告后修改）",
                change_reason="集成测试报告快照",
            ),
        )

    _request_two, second = _generate(settings, principal, session_id)
    assert second.report_version == 2
    assert second.content_hash != first_hash

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        stored_first = svc.reports.snapshot(principal.tenant_id, first.id)
        assert stored_first is not None
        assert stored_first.content_hash == first_hash, "generated reports must stay immutable"
        history = svc.reports.snapshots_for_session(principal.tenant_id, session_id)
        versions = sorted(row.report_version for row in history if row.report_type == "STAGE")
        assert versions == [1, 2]


def test_report_includes_scope_and_risk_flags(principal_bundle) -> None:
    settings, principal = principal_bundle
    message = "普通病区夜班至少 4 个护士，这个还要问护理部，可能要调整。"
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, message)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    _request, snapshot = _generate(settings, principal, session_id)
    payloads = snapshot.snapshot_json["requirements"]
    assert payloads
    assert payloads[0]["scope"], "report must carry the requirement scope"
    assert "EXTERNAL_CONFIRMATION_REQUIRED" in payloads[0]["risk_flags"]
    assert "适用范围" in snapshot.content_md
    assert "风险标记" in snapshot.content_md
    assert "EXTERNAL_CONFIRMATION_REQUIRED" in snapshot.content_md


def test_change_report_lists_before_and_after_versions(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = svc.requirements.list_for_session(principal.tenant_id, session_id)[0]
        requirement_id = requirement.id
        assert requirement.status == "TO_CONFIRM"
        svc.requirement_service.confirm(
            principal,
            requirement_id,
            ConfirmRequirementRequest(expected_version=requirement.current_version),
        )

    _request_one, first_change = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    first_payload = next(
        item
        for item in first_change.snapshot_json["requirements"]
        if item["requirement_id"] == str(requirement_id)
    )
    assert first_payload["change_type"] == "CREATED"
    assert first_payload["previous_version_no"] is None

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        svc.requirement_service.update(
            principal,
            requirement_id,
            PatchRequirementRequest(
                expected_version=1,
                title="普通病区夜班至少 4 个护士",
                fields=[
                    PatchFieldValue(
                        field_code="minimum_staff",
                        normalized_value=4,
                        value_type="INTEGER",
                        unit_code="PERSON_PER_SHIFT",
                        constraint_type="HARD",
                        scope={"org_unit_code": "WARD_GENERAL"},
                        field_status="TO_CONFIRM",
                    )
                ],
                change_reason="变更报告测试",
            ),
        )

    _request_two, second_change = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    payload = next(
        item
        for item in second_change.snapshot_json["requirements"]
        if item["requirement_id"] == str(requirement_id)
    )
    assert payload["previous_version_no"] == 1
    assert payload["version_no"] == 2
    assert payload["change_type"] == "UPDATED"
    changes = {change["field_code"]: change for change in payload["changed_fields"]}
    assert changes["minimum_staff"]["before"] == 3
    assert changes["minimum_staff"]["after"] == 4
    assert "V1 → V2" in second_change.content_md
    assert "变更字段" in second_change.content_md
    assert "minimum_staff" in second_change.content_md


def test_change_report_only_includes_changed_follow_ups(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    _request_one, first = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    assert any(item["status"] == "OPEN" for item in first.snapshot_json["follow_ups"])

    _request_two, unchanged = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    assert unchanged.snapshot_json["requirements"] == []
    assert unchanged.snapshot_json["follow_ups"] == [], "unchanged follow-ups must not repeat"

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        requirement = svc.requirements.list_for_session(principal.tenant_id, session_id)[0]
        follow_up = svc.follow_ups.list_for_requirement(principal.tenant_id, requirement.id)[0]
        svc.follow_up_service.update(
            principal,
            follow_up.id,
            UpdateFollowUpRequest(expected_status="OPEN", status="RESOLVED"),
        )

    _request_three, changed = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    assert any(item["status"] == "RESOLVED" for item in changed.snapshot_json["follow_ups"])


def test_change_report_only_includes_changed_conflicts(principal_bundle) -> None:
    settings, principal = principal_bundle
    session_id = create_session(settings, principal)
    message_id = send_message(settings, principal, session_id, MESSAGE)
    assert process_message(settings, principal, session_id, message_id).status.value == "COMPLETED"

    _request_one, _first = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    with session_scope(principal.tenant_id) as db:
        conflict = Conflict(
            tenant_id=principal.tenant_id,
            session_id=session_id,
            conflict_type="VALUE_CONFLICT",
            rule_code="R1_VALUE_CONFLICT_HARD",
            impact_level="HIGH",
            description="变更报告冲突过滤测试",
            detector_type="DETERMINISTIC",
            status="OPEN",
            resolution_question="请确认以哪一条为准。",
        )
        db.add(conflict)
        db.flush()
        conflict_id = conflict.id

    _request_two, created = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    assert any(item["conflict_id"] == str(conflict_id) for item in created.snapshot_json["conflicts"])

    _request_three, unchanged = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    assert all(item["conflict_id"] != str(conflict_id) for item in unchanged.snapshot_json["conflicts"])

    with session_scope(principal.tenant_id) as db:
        svc = services(db, settings)
        svc.conflict_service.resolve(
            principal,
            conflict_id,
            ResolveConflictRequest(resolution_summary="变更报告冲突过滤测试解决"),
        )

    _request_four, resolved = _generate(settings, principal, session_id, report_type=ReportType.CHANGE)
    resolved_items = [
        item for item in resolved.snapshot_json["conflicts"] if item["conflict_id"] == str(conflict_id)
    ]
    assert resolved_items and resolved_items[0]["status"] == "RESOLVED"
