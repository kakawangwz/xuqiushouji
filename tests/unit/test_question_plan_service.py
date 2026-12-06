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

    def add(self, node: SessionQuestionNode) -> None:
        self.nodes.append(node)

    def for_dimension(self, tenant_id: uuid.UUID, session_id: uuid.UUID, dimension: str):
        return [node for node in self.nodes if node.dimension_code == dimension]

    def by_question_ids(self, tenant_id: uuid.UUID, session_id: uuid.UUID, question_ids: list[str]):
        return [node for node in self.nodes if node.question_id in question_ids]

    def list_for_session(self, tenant_id: uuid.UUID, session_id: uuid.UUID):
        return list(self.nodes)


def make_node(
    *,
    status: QuestionNodeStatus = QuestionNodeStatus.READY,
    covered: list[str] | None = None,
    follow_up_asks: int = 0,
    question_id: str = "Q-GOAL",
    completion_mode: str | None = None,
) -> SessionQuestionNode:
    coverage: dict[str, Any] = {
        "text_zh": "目标与范围",
        "expected_fields": EXPECTED,
        "required_fields": REQUIRED,
        "depends_on": [],
        "covered_fields": covered or [],
        "missing_fields": [],
        "follow_up_asks": follow_up_asks,
        "partial": False,
    }
    if completion_mode is not None:
        coverage["completion_mode"] = completion_mode
    return SessionQuestionNode(
        tenant_id=TENANT,
        session_id=SESSION,
        template_code="hospital_roster_general",
        template_version="1.0.1",
        question_id=question_id,
        dimension_code=DimensionCode.GOAL_SCOPE.value,
        status=status.value,
        priority=100,
        position=1,
        answer_coverage_json=coverage,
    )


def make_service(*nodes: SessionQuestionNode) -> QuestionPlanService:
    return QuestionPlanService(
        sessions=cast(Any, None),
        nodes=cast(Any, FakeNodeRepository(list(nodes))),
    )


def make_session() -> Any:
    return SimpleNamespace(tenant_id=TENANT, id=SESSION)


def _selection(
    service: QuestionPlanService, node: SessionQuestionNode, *, follow_up: bool
) -> QuestionSelection:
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


def test_first_ask_marks_only_the_main_question_asked() -> None:
    main = make_node(status=QuestionNodeStatus.READY, covered=[])
    other = make_node(status=QuestionNodeStatus.READY, covered=[])
    other.question_id = "Q-ORG"
    service = make_service(main, other)
    selection = QuestionSelection(
        main=service._view(main, frozenset()),
        is_follow_up=False,
    )

    service.mark_asked(make_session(), selection)

    assert main.status == QuestionNodeStatus.ASKED.value
    assert other.status == QuestionNodeStatus.READY.value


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


def _template_content(completion_mode: str = "ANSWER") -> dict[str, Any]:
    return {
        "dimensions": [
            {
                "dimension_code": "GOAL_SCOPE",
                "label_zh": "测试阶段",
                "questions": [
                    {
                        "question_id": "Q-TEST-1",
                        "dimension_code": "GOAL_SCOPE",
                        "text_zh": "测试问题",
                        "priority": 100,
                        "completion_mode": completion_mode,
                        "required_fields": ["goal_summary"],
                        "expected_fields": ["goal_summary", "success_criteria"],
                        "depends_on": [],
                    }
                ],
            }
        ]
    }


def _session_row() -> SimpleNamespace:
    return SimpleNamespace(
        tenant_id=TENANT,
        id=SESSION,
        template_code="hospital_roster_general",
        template_version="2.0.0",
    )


def test_materialize_stores_completion_mode() -> None:
    nodes: list[SessionQuestionNode] = []
    service = QuestionPlanService(
        sessions=cast(Any, None),
        nodes=cast(Any, FakeNodeRepository(nodes)),
    )

    created = service.materialize(_session_row(), _template_content("ANSWER"))

    assert len(created) == 1
    assert created[0].answer_coverage_json["completion_mode"] == "ANSWER"
    assert nodes == created


def test_node_without_completion_mode_defaults_to_fields() -> None:
    node = make_node(status=QuestionNodeStatus.ASKED, covered=["goal_summary"])
    service = make_service(node)

    assert service._view(node, frozenset()).completion_mode == "FIELDS"


def test_answer_node_is_not_completed_by_field_coverage() -> None:
    node = make_node(
        status=QuestionNodeStatus.ASKED,
        covered=["goal_summary"],
        completion_mode="ANSWER",
    )
    service = make_service(node)

    service.update_coverage(
        make_session(),
        dimension_code=DimensionCode.GOAL_SCOPE,
        covered_fields=set(EXPECTED),
        critical_fields=frozenset(),
    )

    assert node.status == QuestionNodeStatus.ASKED.value
    assert node.answer_coverage_json["missing_fields"] == []
    assert node.answer_coverage_json["partial"] is False


def test_mark_answered_advances_asked_answer_node_and_records_partial() -> None:
    node = make_node(
        status=QuestionNodeStatus.ASKED,
        covered=REQUIRED,
        completion_mode="ANSWER",
    )
    service = make_service(node)

    service.mark_answered(make_session(), "Q-GOAL")

    assert node.status == QuestionNodeStatus.ENOUGH_INFO.value
    assert node.answer_coverage_json["partial"] is True
    assert node.answer_coverage_json["missing_fields"] == [
        "effective_period",
        "success_criteria",
    ]


def test_mark_answered_ignores_ready_or_fields_nodes() -> None:
    ready = make_node(
        status=QuestionNodeStatus.READY,
        completion_mode="ANSWER",
        question_id="Q-READY",
    )
    fields = make_node(
        status=QuestionNodeStatus.ASKED,
        question_id="Q-FIELDS",
    )
    service = make_service(ready, fields)

    service.mark_answered(make_session(), "Q-READY")
    service.mark_answered(make_session(), "Q-FIELDS")

    assert ready.status == QuestionNodeStatus.READY.value
    assert fields.status == QuestionNodeStatus.ASKED.value
