from typing import Any, cast

from roster_agent.application.dto.reply import AssistantReplyOutcome
from roster_agent.application.services.agent_orchestrator import AgentOrchestrator
from roster_agent.application.services.response_composer import ResponseComposer
from roster_agent.domain.enums import DimensionCode, QuestionNodeStatus
from roster_agent.domain.question_plan.planner import QuestionNodeView, QuestionSelection


class FakeQuestionPlans:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, QuestionSelection]] = []
        self.answered: list[tuple[Any, str]] = []

    def mark_asked(self, session: Any, selection: QuestionSelection) -> None:
        self.calls.append((session, selection))

    def mark_answered(self, session: Any, question_id: str) -> None:
        self.answered.append((session, question_id))


def _selection(
    *,
    status: QuestionNodeStatus = QuestionNodeStatus.READY,
    completion_mode: str = "FIELDS",
    question_id: str = "Q-GOAL",
    text_zh: str = "这次需求收集主要想解决排班中的什么问题？",
) -> QuestionSelection:
    return QuestionSelection(
        main=QuestionNodeView(
            question_id=question_id,
            dimension_code=DimensionCode.GOAL_SCOPE,
            status=status,
            priority=100,
            position=1,
            text_zh=text_zh,
            completion_mode=completion_mode,
        )
    )


def _asked_answer_selection() -> QuestionSelection:
    return _selection(
        status=QuestionNodeStatus.ASKED,
        completion_mode="ANSWER",
        text_zh="请描述最近一次排班的全过程。",
    )


def _outcome(asked_question_id: str | None) -> AssistantReplyOutcome:
    return AssistantReplyOutcome(
        text="回复文本",
        content_status="SAFE",
        source="LLM" if asked_question_id else "PRODUCT_HELP",
        asked_question_id=asked_question_id,
    )


def _orchestrator_with_fake_plan() -> tuple[AgentOrchestrator, FakeQuestionPlans]:
    orchestrator = object.__new__(AgentOrchestrator)
    plans = FakeQuestionPlans()
    orchestrator.question_plans = plans  # type: ignore[assignment]
    return orchestrator, plans


def test_orchestrator_receives_the_reply_service() -> None:
    reply_service = object()
    orchestrator = AgentOrchestrator(
        sessions=cast(Any, None),
        messages=cast(Any, None),
        analyses=cast(Any, None),
        jobs=cast(Any, None),
        requirements=cast(Any, None),
        conflicts=cast(Any, None),
        follow_ups=cast(Any, None),
        question_plans=cast(Any, None),
        context_builder=cast(Any, None),
        analyzer=cast(Any, None),
        composer=ResponseComposer(),
        reply_service=cast(Any, reply_service),
        events=cast(Any, None),
        lease=cast(Any, None),
        audit=cast(Any, None),
        authz=cast(Any, None),
    )

    assert orchestrator.reply_service is reply_service


def test_missing_reply_fields_use_catalog_labels() -> None:
    selection = QuestionSelection(
        main=_selection().main,
        missing_fields=("effective_period",),
        is_follow_up=True,
    )

    fields = AgentOrchestrator._missing_reply_fields(selection)

    assert len(fields) == 1
    assert fields[0].field_code == "effective_period"
    assert fields[0].label_zh


def test_matching_llm_reply_marks_question_asked() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()
    selection = _selection()
    session = object()

    orchestrator._mark_asked_if_needed(
        session=session,
        selection=selection,
        conflict_question=None,
        outcome=_outcome(selection.main.question_id),
    )

    assert plans.calls == [(session, selection)]


def test_redirect_reply_that_asked_question_marks_asked() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()
    selection = _selection()
    session = object()
    outcome = AssistantReplyOutcome(
        text="先回到排班：您希望按病区确认吗？",
        content_status="SAFE",
        source="LLM",
        prompt_code="redirect_reply",
        asked_question_id=selection.main.question_id,
    )

    orchestrator._mark_asked_if_needed(
        session=session,
        selection=selection,
        conflict_question=None,
        outcome=outcome,
    )

    assert plans.calls == [(session, selection)]


def test_non_question_reply_does_not_mark_question_asked() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()

    orchestrator._mark_asked_if_needed(
        session=object(),
        selection=_selection(),
        conflict_question=None,
        outcome=_outcome(None),
    )

    assert plans.calls == []


def test_conflict_question_and_mismatched_reply_do_not_mark_asked() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()
    selection = _selection()

    orchestrator._mark_asked_if_needed(
        session=object(),
        selection=selection,
        conflict_question=object(),
        outcome=_outcome(selection.main.question_id),
    )
    orchestrator._mark_asked_if_needed(
        session=object(),
        selection=selection,
        conflict_question=None,
        outcome=_outcome("Q-OTHER"),
    )

    assert plans.calls == []


def test_substantive_add_answer_marks_answer_question_answered() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()
    session = object()
    selection = _asked_answer_selection()

    orchestrator._mark_answered_if_needed(
        session=session,
        selection=selection,
        intents=frozenset({"ADD_REQUIREMENT"}),
        priority_question=None,
    )

    assert plans.answered == [(session, selection.main.question_id)]


def test_modify_answer_marks_answer_question_answered() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()
    session = object()
    selection = _asked_answer_selection()

    orchestrator._mark_answered_if_needed(
        session=session,
        selection=selection,
        intents=frozenset({"MODIFY_REQUIREMENT"}),
        priority_question=None,
    )

    assert plans.answered == [(session, selection.main.question_id)]


def test_clarifying_question_does_not_advance() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()

    orchestrator._mark_answered_if_needed(
        session=object(),
        selection=_asked_answer_selection(),
        intents=frozenset({"ADD_REQUIREMENT", "ASK_QUESTION"}),
        priority_question=None,
    )

    assert plans.answered == []


def test_non_answer_intents_do_not_advance() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()

    for intent in (
        "OFF_TOPIC",
        "OUT_OF_SCOPE",
        "SKIP",
        "DEFER",
        "LISTEN",
        "SENSITIVE_PRIVACY",
        "REPORT",
        "CLOSE_SESSION",
    ):
        orchestrator._mark_answered_if_needed(
            session=object(),
            selection=_asked_answer_selection(),
            intents=frozenset({"ADD_REQUIREMENT", intent}),
            priority_question=None,
        )

    assert plans.answered == []


def test_priority_question_does_not_advance() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()

    orchestrator._mark_answered_if_needed(
        session=object(),
        selection=_asked_answer_selection(),
        intents=frozenset({"ADD_REQUIREMENT"}),
        priority_question=("Q-DISCREPANCY", "之前 X，现在改成 Y，按最新 Y 更新吗？"),
    )

    assert plans.answered == []


def test_fields_node_is_not_answer_advanced() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()

    orchestrator._mark_answered_if_needed(
        session=object(),
        selection=_selection(status=QuestionNodeStatus.ASKED, completion_mode="FIELDS"),
        intents=frozenset({"ADD_REQUIREMENT"}),
        priority_question=None,
    )

    assert plans.answered == []


def test_non_asked_answer_node_is_not_advanced() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()

    orchestrator._mark_answered_if_needed(
        session=object(),
        selection=_selection(status=QuestionNodeStatus.READY, completion_mode="ANSWER"),
        intents=frozenset({"ADD_REQUIREMENT"}),
        priority_question=None,
    )

    assert plans.answered == []


def test_no_selection_does_not_advance() -> None:
    orchestrator, plans = _orchestrator_with_fake_plan()

    orchestrator._mark_answered_if_needed(
        session=object(),
        selection=None,
        intents=frozenset({"ADD_REQUIREMENT"}),
        priority_question=None,
    )

    assert plans.answered == []
