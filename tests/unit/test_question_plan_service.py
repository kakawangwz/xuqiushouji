import uuid
from types import SimpleNamespace
from typing import Any, cast

from roster_agent.application.services.question_plan_service import QuestionPlanService
from roster_agent.domain.enums import DimensionCode, QuestionNodeStatus
from roster_agent.domain.question_plan.planner import MAX_FOLLOW_UP_ASKS, QuestionSelection
from roster_agent.infrastructure.db.models.question_plan import SessionQuestionNode

TENANT = uuid.uuid4()
SESSION = uuid.uuid4()
EXPECTED = ["goal_summary", "scope_org_unit", "effective_period", "success_criteria"]
REQUIRED = ["scope_org_unit", "goal_summary"]


class FakeNodeRepository:
    def __init__(self, nodes: list[SessionQuestionNode]) -> None:
        self.nodes = nodes
        self.session = SimpleNamespace(flush=lambda: None)

    def for_dimension(self, tenant_id: uuid.UUID, session_id: uuid.UUID, dimension: str):
        return [node for node in self.nodes if node.dimension_code == dimension]

    def by_question_ids(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, question_ids: list[str]
    ):
        return [node for node in self.nodes if node.question_id in question_ids]

    def list_for_session(self, tenant_id: uuid.UUID, session_id: uuid.UUID):
        return list(self.nodes)


def make_node(
    *,
    status: QuestionNodeStatus = QuestionNodeStatus.READY,
    covered: list[str] | None = None,
    follow_up_asks: int = 0,
) -> SessionQuestionNode:
    return SessionQuestionNode(
        tenant_id=TENANT,
        session_id=SESSION,
        template_code="hospital_roster_general",
        template_version="1.0.1",
        question_id="Q-GOAL",
        dimension_code=DimensionCode.GOAL_SCOPE.value,
        status=status.value,
        priority=100,
        position=1,
        answer_coverage_json={
            "text_zh": "目标与范围",
            "expected_fields": EXPECTED,
            "required_fields": REQUIRED,
            "depends_on": [],
            "covered_fields": covered or [],
            "missing_fields": [],
            "follow_up_asks": follow_up_asks,
            "partial": False,
        },
    )


def make_service(*nodes: SessionQuestionNode) -> QuestionPlanService:
    return QuestionPlanService(
        sessions=cast(Any, None),
        nodes=cast(Any, FakeNodeRepository(list(nodes))),
    )


def make_session() -> Any:
    return SimpleNamespace(tenant_id=TENANT, id=SESSION)


def _selection(service: QuestionPlanService, node: SessionQuestionNode, *, follow_up: bool) -> QuestionSelection:
    view = service._view(node, frozenset())
    return QuestionSelection(
        main=view,
        missing_fields=view.missing_fields,
        is_follow_up=follow_up,
    )


def test_update_coverage_keeps_asked_and_orders_required_missing_first() -> None:
    node = make_node(status=QuestionNodeStatus.ASKED, covered=["goal_summary"])
    service = make_service(node)

    service.update_coverage(
        make_session(),
        dimension_code=DimensionCode.GOAL_SCOPE,
        covered_fields={"goal_summary"},
        critical_fields=frozenset(),
    )

    coverage = node.answer_coverage_json
    assert node.status == QuestionNodeStatus.ASKED.value
    assert coverage["missing_fields"] == [
        "scope_org_unit",
        "effective_period",
        "success_criteria",
    ]
    assert coverage["partial"] is False


def test_update_coverage_completes_when_expected_fields_covered() -> None:
    node = make_node(status=QuestionNodeStatus.ASKED, covered=["goal_summary"])
    service = make_service(node)

    service.update_coverage(
        make_session(),
        dimension_code=DimensionCode.GOAL_SCOPE,
        covered_fields=set(EXPECTED),
        critical_fields=frozenset(),
    )

    coverage = node.answer_coverage_json
    assert node.status == QuestionNodeStatus.ENOUGH_INFO.value
    assert coverage["missing_fields"] == []
    assert coverage["partial"] is False


def test_first_ask_does_not_increment_follow_up_count() -> None:
    node = make_node(status=QuestionNodeStatus.READY, covered=[])
    service = make_service(node)

    service.mark_asked(make_session(), _selection(service, node, follow_up=False))

    assert node.status == QuestionNodeStatus.ASKED.value
    assert node.answer_coverage_json["follow_up_asks"] == 0


def test_follow_up_does_not_mark_related_questions_asked() -> None:
    main = make_node(status=QuestionNodeStatus.ASKED, covered=REQUIRED)
    related = make_node(status=QuestionNodeStatus.READY, covered=[])
    related.question_id = "Q-ORG"
    service = make_service(main, related)
    related_view = service._view(related, frozenset())
    selection = QuestionSelection(
        main=service._view(main, frozenset()),
        related=(related_view,),
        missing_fields=("effective_period",),
        is_follow_up=True,
    )

    service.mark_asked(make_session(), selection)

    assert related.status == QuestionNodeStatus.READY.value


def test_first_ask_marks_related_questions_asked() -> None:
    main = make_node(status=QuestionNodeStatus.READY, covered=[])
    related = make_node(status=QuestionNodeStatus.READY, covered=[])
    related.question_id = "Q-ORG"
    service = make_service(main, related)
    selection = QuestionSelection(
        main=service._view(main, frozenset()),
        related=(service._view(related, frozenset()),),
        is_follow_up=False,
    )

    service.mark_asked(make_session(), selection)

    assert main.status == QuestionNodeStatus.ASKED.value
    assert related.status == QuestionNodeStatus.ASKED.value


def test_follow_up_cap_marks_partial_and_later_completion_clears_it() -> None:
    node = make_node(
        status=QuestionNodeStatus.ASKED,
        covered=REQUIRED,
        follow_up_asks=0,
    )
    service = make_service(node)

    service.mark_asked(make_session(), _selection(service, node, follow_up=True))
    assert node.status == QuestionNodeStatus.ASKED.value
    assert node.answer_coverage_json["follow_up_asks"] == 1

    service.mark_asked(make_session(), _selection(service, node, follow_up=True))
    assert node.status == QuestionNodeStatus.ENOUGH_INFO.value
    assert node.answer_coverage_json["follow_up_asks"] == MAX_FOLLOW_UP_ASKS
    assert node.answer_coverage_json["partial"] is True
    assert node.answer_coverage_json["missing_fields"] == [
        "effective_period",
        "success_criteria",
    ]

    service.update_coverage(
        make_session(),
        dimension_code=DimensionCode.GOAL_SCOPE,
        covered_fields=set(EXPECTED),
        critical_fields=frozenset(),
    )
    assert node.answer_coverage_json["partial"] is False
    assert node.answer_coverage_json["missing_fields"] == []


def test_next_question_finalizes_exhausted_asked_node() -> None:
    node = make_node(
        status=QuestionNodeStatus.ASKED,
        covered=REQUIRED,
        follow_up_asks=MAX_FOLLOW_UP_ASKS,
    )
    service = make_service(node)

    selection = service.next_question(make_session(), critical_fields=frozenset())

    assert selection is None
    assert node.status == QuestionNodeStatus.ENOUGH_INFO.value
    assert node.answer_coverage_json["partial"] is True
