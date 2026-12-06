"""Question planner: dependencies, suppression, one-main-question rule."""

from __future__ import annotations

from roster_agent.domain.enums import DimensionCode, QuestionNodeStatus
from roster_agent.domain.question_plan.planner import QuestionNodeView, QuestionPlanner

P = QuestionPlanner()


def node(
    question_id: str,
    *,
    dimension: DimensionCode = DimensionCode.STAFFING_COVERAGE,
    status: QuestionNodeStatus = QuestionNodeStatus.NOT_STARTED,
    priority: int = 50,
    position: int = 1,
    depends_on: tuple[str, ...] = (),
    coverage: float = 0.0,
    completion_mode: str = "FIELDS",
) -> QuestionNodeView:
    return QuestionNodeView(
        question_id=question_id,
        dimension_code=dimension,
        status=status,
        priority=priority,
        position=position,
        depends_on=depends_on,
        coverage=coverage,
        completion_mode=completion_mode,
    )


def test_selects_single_highest_priority_question() -> None:
    selection = P.select_next(
        (
            node("low", priority=10, position=1),
            node("high", priority=90, position=2),
        )
    )
    assert selection is not None
    assert selection.main.question_id == "high"


def test_dependency_blocks_question() -> None:
    selection = P.select_next(
        (
            node("parent", status=QuestionNodeStatus.NOT_STARTED, priority=10),
            node("child", priority=99, depends_on=("parent",)),
        )
    )
    assert selection is not None
    assert selection.main.question_id == "parent"


def test_satisfied_dependency_unlocks() -> None:
    selection = P.select_next(
        (
            node("parent", status=QuestionNodeStatus.ENOUGH_INFO),
            node("child", priority=99, depends_on=("parent",)),
        )
    )
    assert selection is not None
    assert selection.main.question_id == "child"


def test_skipped_and_deferred_are_never_selected() -> None:
    selection = P.select_next(
        (
            node("skipped", status=QuestionNodeStatus.SKIPPED, priority=100),
            node("deferred", status=QuestionNodeStatus.DEFERRED, priority=99),
            node("ready", status=QuestionNodeStatus.READY, priority=1),
        )
    )
    assert selection is not None
    assert selection.main.question_id == "ready"


def test_asked_question_remains_current_until_answered() -> None:
    selection = P.select_next(
        (
            node("asked", status=QuestionNodeStatus.ASKED, priority=90),
            node("fresh", status=QuestionNodeStatus.NOT_STARTED, priority=10),
        )
    )
    assert selection is not None
    assert selection.main.question_id == "asked"
    assert selection.reason == "AWAITING_ANSWER"


def test_asked_node_returns_missing_fields_as_follow_up() -> None:
    asked = QuestionNodeView(
        question_id="asked",
        dimension_code=DimensionCode.GOAL_SCOPE,
        status=QuestionNodeStatus.ASKED,
        priority=90,
        position=1,
        missing_fields=("effective_period", "success_criteria"),
        follow_up_asks=1,
    )

    selection = P.select_next((asked,))

    assert selection is not None
    assert selection.main.question_id == "asked"
    assert selection.missing_fields == ("effective_period", "success_criteria")
    assert selection.is_follow_up is True
    assert selection.reason == "AWAITING_ANSWER"
    assert selection.main.completion_mode == "FIELDS"


def test_asked_answer_node_does_not_emit_field_follow_up() -> None:
    asked = QuestionNodeView(
        question_id="asked-open",
        dimension_code=DimensionCode.GOAL_SCOPE,
        status=QuestionNodeStatus.ASKED,
        priority=90,
        position=1,
        missing_fields=("success_criteria",),
        follow_up_asks=1,
        completion_mode="ANSWER",
    )

    selection = P.select_next((asked,))

    assert selection is not None
    assert selection.main.question_id == "asked-open"
    assert selection.main.completion_mode == "ANSWER"
    assert selection.missing_fields == ()
    assert selection.is_follow_up is False
    assert selection.reason == "AWAITING_ANSWER"


def test_nothing_eligible_returns_none() -> None:
    assert (
        P.select_next(
            (
                node("done", status=QuestionNodeStatus.ENOUGH_INFO),
                node("skipped", status=QuestionNodeStatus.SKIPPED),
            )
        )
        is None
    )


def test_conflict_question_takes_precedence() -> None:
    conflict = node("conflict-q", priority=0)
    selection = P.select_next((node("normal", priority=100),), conflict_question=conflict)
    assert selection is not None
    assert selection.main.question_id == "conflict-q"
    assert selection.reason == "OPEN_CONFLICT_NEEDS_CLARIFICATION"
