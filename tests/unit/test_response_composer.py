from roster_agent.application.services.response_composer import (
    PRODUCT_HELP_REPLY,
    ResponseComposer,
)
from roster_agent.domain.enums import DimensionCode, Intent, QuestionNodeStatus
from roster_agent.domain.question_plan.planner import QuestionNodeView, QuestionSelection


def test_product_help_reply_does_not_use_selected_question() -> None:
    selection = QuestionSelection(
        main=QuestionNodeView(
            question_id="Q-GOAL",
            dimension_code=DimensionCode.GOAL_SCOPE,
            status=QuestionNodeStatus.READY,
            priority=100,
            position=1,
            text_zh="这次需求收集主要想解决排班中的什么问题？范围是全院、某个院区，还是具体科室/病区？",
        )
    )

    reply = ResponseComposer().compose(
        session_status="COLLECTING",
        intents={Intent.PRODUCT_HELP},
        selection=selection,
        captured_count=0,
    )

    assert reply == PRODUCT_HELP_REPLY
    assert "这次需求收集" not in reply
    assert "？" not in reply


def test_missing_field_fallback_asks_only_the_first_missing_field() -> None:
    selection = QuestionSelection(
        main=QuestionNodeView(
            question_id="Q-GOAL",
            dimension_code=DimensionCode.GOAL_SCOPE,
            status=QuestionNodeStatus.ASKED,
            priority=100,
            position=1,
            text_zh="这次需求收集主要想解决排班中的什么问题？范围是全院、某个院区，还是具体科室/病区？",
        )
    )

    reply = ResponseComposer().compose(
        session_status="COLLECTING",
        intents={Intent.ADD_REQUIREMENT},
        selection=selection,
        captured_count=2,
        missing_field_labels=("生效周期", "验收标准"),
    )

    assert reply == "好的，我先把这点记下来。关于「生效周期」，您能具体说说吗？"
    assert "维度" not in reply
    assert "effective_period" not in reply
    assert "这次需求收集" not in reply
    assert reply.count("？") == 1


def test_missing_field_fallback_without_captured_prefix() -> None:
    selection = QuestionSelection(
        main=QuestionNodeView(
            question_id="Q-GOAL",
            dimension_code=DimensionCode.GOAL_SCOPE,
            status=QuestionNodeStatus.ASKED,
            priority=100,
            position=1,
            text_zh="这次需求收集主要想解决排班中的什么问题？",
        )
    )

    reply = ResponseComposer().compose(
        session_status="COLLECTING",
        intents={Intent.ADD_REQUIREMENT},
        selection=selection,
        captured_count=0,
        missing_field_labels=("生效周期", "验收标准"),
    )

    assert reply == "关于「生效周期」，您能具体说说吗？"
    assert "维度" not in reply


def test_planned_question_fallback_does_not_expose_dimension_count() -> None:
    selection = QuestionSelection(
        main=QuestionNodeView(
            question_id="Q-GOAL",
            dimension_code=DimensionCode.GOAL_SCOPE,
            status=QuestionNodeStatus.READY,
            priority=100,
            position=1,
            text_zh="这次需求收集主要想解决排班中的什么问题？",
        )
    )

    reply = ResponseComposer().compose(
        session_status="COLLECTING",
        intents={Intent.ADD_REQUIREMENT},
        selection=selection,
        captured_count=3,
    )

    assert "维度" not in reply
    assert "我先确认一个问题" not in reply
    assert "这次需求收集主要想解决排班中的什么问题？" in reply
