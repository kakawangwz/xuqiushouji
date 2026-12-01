from typing import Any, cast

from roster_agent.application.dto.reply import AssistantReplyOutcome
from roster_agent.application.services.agent_orchestrator import AgentOrchestrator
from roster_agent.application.services.response_composer import ResponseComposer
from roster_agent.domain.enums import DimensionCode, QuestionNodeStatus
from roster_agent.domain.question_plan.planner import QuestionNodeView, QuestionSelection


class FakeQuestionPlans:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, QuestionSelection]] = []

    def mark_asked(self, session: Any, selection: QuestionSelection) -> None:
        self.calls.append((session, selection))


def _selection() -> QuestionSelection:
    return QuestionSelection(
        main=QuestionNodeView(
            question_id="Q-GOAL",
            dimension_code=DimensionCode.GOAL_SCOPE,
            status=QuestionNodeStatus.READY,
            priority=100,
            position=1,
            text_zh="这次需求收集主要想解决排班中的什么问题？",
        )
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
