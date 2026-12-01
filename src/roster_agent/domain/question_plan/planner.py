"""Deterministic next-question selection (FR-023~FR-027).

Rules encoded:
  * one main question per turn, at most two related small questions from the
    same dimension or a direct dependency of the main question;
  * dependencies must be satisfied before a node can be asked;
  * skipped/deferred questions are never asked again until explicitly reopened;
  * an open high-impact conflict outranks ordinary coverage questions.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from roster_agent.domain.enums import DimensionCode, QuestionNodeStatus

DONE_STATUSES: frozenset[QuestionNodeStatus] = frozenset(
    {QuestionNodeStatus.ENOUGH_INFO, QuestionNodeStatus.NOT_APPLICABLE}
)
#: Never auto-asked.  Only an explicit REOPEN (user action) moves them back.
SUPPRESSED_STATUSES: frozenset[QuestionNodeStatus] = frozenset(
    {
        QuestionNodeStatus.DEFERRED,
        QuestionNodeStatus.SKIPPED,
        QuestionNodeStatus.BLOCKED,
        QuestionNodeStatus.ASKED,
    }
)
ELIGIBLE_STATUSES: frozenset[QuestionNodeStatus] = frozenset(
    {QuestionNodeStatus.NOT_STARTED, QuestionNodeStatus.READY}
)
#: Maximum number of targeted follow-ups after the initial question.
MAX_FOLLOW_UP_ASKS = 2


def ordered_missing_fields(
    required: tuple[str, ...], expected: tuple[str, ...], covered: set[str]
) -> tuple[str, ...]:
    """Return missing fields with unmet required fields first."""
    ordered: list[str] = []
    for field_code in (*required, *expected):
        if field_code not in covered and field_code not in ordered:
            ordered.append(field_code)
    return tuple(ordered)


@dataclass(frozen=True, slots=True)
class QuestionNodeView:
    question_id: str
    dimension_code: DimensionCode
    status: QuestionNodeStatus
    priority: int
    position: int
    depends_on: tuple[str, ...] = ()
    expected_fields: tuple[str, ...] = ()
    required_fields: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()
    follow_up_asks: int = 0
    partial: bool = False
    coverage: float = 0.0
    critical_field_count: int = 0
    text_zh: str = ""


@dataclass(frozen=True, slots=True)
class QuestionSelection:
    main: QuestionNodeView
    related: tuple[QuestionNodeView, ...] = ()
    missing_fields: tuple[str, ...] = ()
    is_follow_up: bool = False
    reason: str = ""
    candidates_considered: int = 0


@dataclass(slots=True)
class ScoringWeights:
    priority_weight: float = 10.0
    coverage_gap_weight: float = 40.0
    critical_field_weight: float = 3.0
    position_penalty: float = 0.001


class QuestionPlanner:
    """Pure planner.  All runtime state is supplied by the caller."""

    def __init__(self, weights: ScoringWeights | None = None) -> None:
        self.weights = weights or ScoringWeights()

    def score(self, node: QuestionNodeView) -> float:
        w = self.weights
        coverage_gap = max(0.0, 1.0 - min(1.0, node.coverage))
        return (
            node.priority * w.priority_weight
            + coverage_gap * w.coverage_gap_weight
            + node.critical_field_count * w.critical_field_weight
            - node.position * w.position_penalty
        )

    @staticmethod
    def _dependencies_satisfied(node: QuestionNodeView, by_id: dict[str, QuestionNodeView]) -> bool:
        for dependency_id in node.depends_on:
            dependency = by_id.get(dependency_id)
            if dependency is not None and dependency.status not in DONE_STATUSES:
                return False
        return True

    def eligible(
        self,
        nodes: tuple[QuestionNodeView, ...],
        *,
        allowed_dimensions: frozenset[DimensionCode] | None = None,
    ) -> tuple[QuestionNodeView, ...]:
        by_id = {node.question_id: node for node in nodes}
        result = []
        for node in nodes:
            if node.status not in ELIGIBLE_STATUSES:
                continue
            if allowed_dimensions is not None and node.dimension_code not in allowed_dimensions:
                continue
            if not self._dependencies_satisfied(node, by_id):
                continue
            result.append(node)
        return tuple(result)

    def select_next(
        self,
        nodes: tuple[QuestionNodeView, ...],
        *,
        conflict_question: QuestionNodeView | None = None,
        allowed_dimensions: frozenset[DimensionCode] | None = None,
        recently_asked_ids: tuple[str, ...] = (),
    ) -> QuestionSelection | None:
        if conflict_question is not None:
            return QuestionSelection(
                main=conflict_question,
                reason="OPEN_CONFLICT_NEEDS_CLARIFICATION",
                candidates_considered=1,
            )

        # An already-asked question stays the current question until the user
        # answers it (coverage reaches ENOUGH_INFO) or skips/defers it. Without
        # this, marking a node ASKED would suppress it and block its dependents,
        # leaving the plan with no next question.
        awaiting = tuple(node for node in nodes if node.status is QuestionNodeStatus.ASKED)
        if awaiting:
            main = max(awaiting, key=lambda node: (node.priority, -node.position))
            return QuestionSelection(
                main=main,
                missing_fields=main.missing_fields,
                is_follow_up=bool(main.missing_fields),
                reason="AWAITING_ANSWER",
                candidates_considered=len(awaiting),
            )

        candidates = self.eligible(nodes, allowed_dimensions=allowed_dimensions)
        if not candidates:
            return None

        recent = set(recently_asked_ids)
        # Prefer not to re-ask what was just asked; fall back if nothing else.
        fresh = tuple(c for c in candidates if c.question_id not in recent) or candidates
        ranked = sorted(fresh, key=lambda n: (-self.score(n), n.position))
        main = ranked[0]

        related_pool = tuple(
            node
            for node in ranked[1:]
            if node.question_id != main.question_id
            and (node.dimension_code is main.dimension_code or main.question_id in node.depends_on)
        )
        related = related_pool[:2]
        return QuestionSelection(
            main=main,
            related=related,
            reason="COVERAGE_GAP",
            candidates_considered=len(candidates),
        )


@dataclass(slots=True)
class ScopeRecalculation:
    to_not_applicable: tuple[str, ...] = ()
    to_not_started: tuple[str, ...] = ()
    reopened: tuple[str, ...] = ()
    unchanged: tuple[str, ...] = field(default_factory=tuple)


def recalculate_for_scope(
    nodes: tuple[QuestionNodeView, ...],
    *,
    allowed_dimensions: frozenset[DimensionCode],
) -> ScopeRecalculation:
    """FR-026: scope narrowing must not silently delete completed work.

    Nodes outside the new scope become NOT_APPLICABLE only when they were never
    asked and never answered; everything with user information is preserved.
    """
    out_of_scope_unstarted: list[str] = []
    back_in_scope: list[str] = []
    reopened: list[str] = []
    untouched: list[str] = []
    for node in nodes:
        in_scope = node.dimension_code in allowed_dimensions
        if in_scope:
            if node.status is QuestionNodeStatus.NOT_APPLICABLE:
                back_in_scope.append(node.question_id)
            else:
                untouched.append(node.question_id)
        else:
            if node.status in {QuestionNodeStatus.NOT_STARTED, QuestionNodeStatus.READY}:
                out_of_scope_unstarted.append(node.question_id)
            elif node.status is QuestionNodeStatus.NOT_APPLICABLE:
                reopened.append(node.question_id)
            else:
                untouched.append(node.question_id)
    return ScopeRecalculation(
        to_not_applicable=tuple(out_of_scope_unstarted),
        to_not_started=tuple(back_in_scope),
        reopened=tuple(reopened),
        unchanged=tuple(untouched),
    )


SCENARIO_DIMENSIONS: dict[str, frozenset[DimensionCode]] = {
    "NEW_SYSTEM": frozenset(DimensionCode),
    "REPLACE_LEGACY": frozenset(DimensionCode),
    "LOCAL_OPTIMIZATION": frozenset(
        {
            DimensionCode.GOAL_SCOPE,
            DimensionCode.CURRENT_PROCESS_PAIN_POINTS,
            DimensionCode.SCHEDULE_CYCLE_SHIFTS,
            DimensionCode.STAFFING_COVERAGE,
            DimensionCode.SOFT_PREFERENCES_FAIRNESS,
            DimensionCode.PRIORITY_ACCEPTANCE,
        }
    ),
}


def allowed_dimensions_for_scenario(scenario_type: str) -> frozenset[DimensionCode]:
    """Scenario parameters narrow the initial plan; the template is shared."""
    return SCENARIO_DIMENSIONS.get(scenario_type, frozenset(DimensionCode))
