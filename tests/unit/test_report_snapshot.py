"""Report snapshot: classification, immutability inputs and hashes (US6/SC-010)."""

from __future__ import annotations

from datetime import UTC, datetime

from roster_agent.domain.enums import (
    AuthorityStatus,
    ConflictStatus,
    ConflictType,
    DimensionCode,
    FollowUpStatus,
    FollowUpType,
    ImpactLevel,
    PriorityStatus,
    RequirementStatus,
    RequirementType,
)
from roster_agent.domain.report.builder import (
    QuestionPlanView,
    ReportConflictView,
    ReportFollowUpView,
    ReportInput,
    ReportRequirementView,
    UnprocessedInputView,
    build_report,
    canonical_json,
    content_hash,
    snapshot_hash,
)

NOW = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)


def requirement(
    display_no: str,
    status: RequirementStatus,
    *,
    authority: AuthorityStatus = AuthorityStatus.NOT_REQUIRED,
) -> ReportRequirementView:
    return ReportRequirementView(
        requirement_id=f"id-{display_no}",
        display_no=display_no,
        title=f"需求 {display_no}",
        description="",
        requirement_type=RequirementType.BUSINESS_RULE,
        dimension_code=DimensionCode.STAFFING_COVERAGE,
        status=status,
        authority_status=authority,
        constraint_type="HARD",
        priority="P1",
        priority_status=PriorityStatus.AI_SUGGESTED,
        version_no=1,
        scope={},
        updated_at=NOW,
    )


def base_input(**overrides: object) -> ReportInput:
    defaults: dict[str, object] = {
        "session_id": "session-1",
        "session_title": "排班需求",
        "scenario_type": "NEW_SYSTEM",
        "session_revision": 7,
        "report_type": "STAGE",
        "report_version": 1,
        "generated_at": NOW,
        "generated_by": "user-1",
        "generated_by_display": "王护士长",
        "requested_after_input_seq": 5,
        "requirements": (
            requirement("REQ-001", RequirementStatus.CONFIRMED),
            requirement("REQ-002", RequirementStatus.TO_CONFIRM, authority=AuthorityStatus.TO_VERIFY),
            requirement("REQ-003", RequirementStatus.WITHDRAWN),
        ),
        "conflicts": (
            ReportConflictView(
                conflict_id="c1",
                conflict_type=ConflictType.VALUE_CONFLICT,
                impact_level=ImpactLevel.HIGH,
                status=ConflictStatus.OPEN,
                description="夜班最低人数不一致",
                requirement_display_nos=("REQ-001", "REQ-002"),
            ),
        ),
        "follow_ups": (
            ReportFollowUpView(
                follow_up_id="f1",
                follow_up_type=FollowUpType.AUTHORITY_SOURCE,
                todo="补充制度依据",
                status=FollowUpStatus.OPEN,
                requirement_display_no="REQ-002",
            ),
        ),
        "unprocessed_inputs": (
            UnprocessedInputView(
                message_id="m1",
                input_seq=5,
                processing_status="FAILED_FINAL",
                error_code="LLM_PROVIDER_ERROR",
            ),
        ),
        "question_plan": (QuestionPlanView(dimension_code=DimensionCode.GOAL_SCOPE, status="ENOUGH_INFO"),),
    }
    defaults.update(overrides)
    return ReportInput(**defaults)  # type: ignore[arg-type]


def test_status_counts_and_withdrawn_appendix() -> None:
    document = build_report(base_input())
    counts = document.snapshot["status_counts"]
    assert counts["CONFIRMED"] == 1
    assert counts["TO_CONFIRM"] == 1
    assert counts["WITHDRAWN"] == 1
    assert [item.display_no for item in document.sections["withdrawn_appendix"]] == ["REQ-003"]
    assert [item.display_no for item in document.sections["active"]] == ["REQ-001", "REQ-002"]


def test_three_attributes_stay_separate_in_snapshot() -> None:
    document = build_report(base_input())
    req = next(r for r in document.snapshot["requirements"] if r["display_no"] == "REQ-002")
    assert req["requirement_type"] == "BUSINESS_RULE"
    assert req["status"] == "TO_CONFIRM"
    assert req["authority_status"] == "TO_VERIFY"
    assert req["priority_is_suggestion"] is True


def test_unresolved_items_prevent_collection_complete() -> None:
    document = build_report(base_input())
    assert document.unresolved["unresolved_total"] == 4
    assert document.collection_complete is False
    complete = build_report(
        base_input(
            conflicts=(),
            follow_ups=(),
            unprocessed_inputs=(),
            requirements=(requirement("REQ-001", RequirementStatus.CONFIRMED),),
        )
    )
    assert complete.collection_complete is True


def test_snapshot_hash_is_deterministic_and_content_sensitive() -> None:
    first = build_report(base_input())
    second = build_report(base_input())
    assert canonical_json(first.snapshot) == canonical_json(second.snapshot)
    assert snapshot_hash(first) == snapshot_hash(second)

    changed = build_report(base_input(session_revision=8))
    assert snapshot_hash(changed) != snapshot_hash(first)
    assert content_hash("abc") == content_hash("abc")
    assert content_hash("abc") != content_hash("abd")
