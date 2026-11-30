"""Materialise the template plan and apply user dialogue controls (FR-023~027)."""

from __future__ import annotations

import uuid
from typing import Any

from roster_agent.domain.enums import (
    DimensionCode,
    QuestionNodeStatus,
    QuestionPlanAction,
    ReasonCode,
)
from roster_agent.domain.errors import DomainError, VersionConflict
from roster_agent.domain.question_plan.planner import (
    QuestionNodeView,
    QuestionPlanner,
    QuestionSelection,
    recalculate_for_scope,
)
from roster_agent.infrastructure.db.models.question_plan import SessionQuestionNode
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.question_plan_repository import (
    QuestionNodeRepository,
)
from roster_agent.infrastructure.db.repositories.session_repository import SessionRepository


class QuestionPlanService:
    def __init__(
        self,
        *,
        sessions: SessionRepository,
        nodes: QuestionNodeRepository,
        planner: QuestionPlanner | None = None,
    ) -> None:
        self.sessions = sessions
        self.nodes = nodes
        self.planner = planner or QuestionPlanner()

    # -- materialisation -----------------------------------------------------
    def materialize(
        self,
        session: Session,
        template_content: dict[str, Any],
        *,
        allowed_dimensions: frozenset[DimensionCode] | None = None,
    ) -> list[SessionQuestionNode]:
        created: list[SessionQuestionNode] = []
        position = 0
        for dimension in template_content.get("dimensions", []):
            dimension_code = DimensionCode(dimension["dimension_code"])
            for question in dimension.get("questions", []):
                position += 1
                status = QuestionNodeStatus.NOT_STARTED
                if allowed_dimensions is not None and dimension_code not in allowed_dimensions:
                    status = QuestionNodeStatus.NOT_APPLICABLE
                node = SessionQuestionNode(
                    tenant_id=session.tenant_id,
                    session_id=session.id,
                    template_code=session.template_code,
                    template_version=session.template_version,
                    question_id=question["question_id"],
                    dimension_code=dimension_code.value,
                    status=status.value,
                    priority=int(question.get("priority", 50)),
                    position=position,
                    answer_coverage_json={
                        "text_zh": question.get("text_zh", ""),
                        "expected_fields": question.get("expected_fields", []),
                        "depends_on": question.get("depends_on", []),
                        "covered_fields": [],
                    },
                )
                self.nodes.add(node)
                created.append(node)
        return created

    # -- views ---------------------------------------------------------------
    def _view(self, node: SessionQuestionNode, catalog_critical: frozenset[str]) -> QuestionNodeView:
        coverage = node.answer_coverage_json or {}
        expected = tuple(coverage.get("expected_fields", []))
        covered = set(coverage.get("covered_fields", []))
        ratio = len(covered & set(expected)) / len(expected) if expected else 0.0
        return QuestionNodeView(
            question_id=node.question_id,
            dimension_code=DimensionCode(node.dimension_code),
            status=QuestionNodeStatus(node.status),
            priority=node.priority,
            position=node.position,
            depends_on=tuple(coverage.get("depends_on", [])),
            expected_fields=expected,
            coverage=ratio,
            critical_field_count=len([f for f in expected if f in catalog_critical]),
            text_zh=str(coverage.get("text_zh", "")),
        )

    def views(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, *, critical_fields: frozenset[str]
    ) -> tuple[QuestionNodeView, ...]:
        nodes = self.nodes.list_for_session(tenant_id, session_id)
        return tuple(self._view(node, critical_fields) for node in nodes)

    def next_question(
        self,
        session: Session,
        *,
        critical_fields: frozenset[str],
        conflict_question: QuestionNodeView | None = None,
    ) -> QuestionSelection | None:
        return self.planner.select_next(
            self.views(session.tenant_id, session.id, critical_fields=critical_fields),
            conflict_question=conflict_question,
        )

    def mark_asked(self, session: Session, selection: QuestionSelection) -> None:
        """Called only when the assistant actually asks the question."""
        for node in self.nodes.by_question_ids(
            session.tenant_id,
            session.id,
            [selection.main.question_id, *(q.question_id for q in selection.related)],
        ):
            if node.status in {QuestionNodeStatus.NOT_STARTED.value, QuestionNodeStatus.READY.value}:
                node.status = QuestionNodeStatus.ASKED.value
        self.nodes.session.flush()

    # -- controls ------------------------------------------------------------
    def apply_action(
        self,
        session: Session,
        *,
        action: QuestionPlanAction,
        question_ids: list[str],
        expected_plan_revision: int,
        reason: str,
    ) -> int:
        if session.question_plan_revision != expected_plan_revision:
            raise VersionConflict(
                "Question plan revision is stale",
                details={
                    "expected": expected_plan_revision,
                    "actual": session.question_plan_revision,
                },
            )
        nodes = self.nodes.by_question_ids(session.tenant_id, session.id, question_ids)
        if len(nodes) != len(set(question_ids)):
            raise DomainError("Unknown question id in plan update", details={"question_ids": question_ids})
        if action is QuestionPlanAction.SKIP:
            target = QuestionNodeStatus.SKIPPED
        elif action is QuestionPlanAction.DEFER:
            target = QuestionNodeStatus.DEFERRED
        elif action is QuestionPlanAction.REOPEN:
            target = QuestionNodeStatus.READY
        else:
            target = None
        if target is not None:
            for node in nodes:
                node.status = target.value
                coverage = dict(node.answer_coverage_json or {})
                coverage["last_action_reason"] = reason
                node.answer_coverage_json = coverage
        if action is QuestionPlanAction.REORDER:
            ordered = [node for qid in question_ids for node in nodes if node.question_id == qid]
            remaining = [
                node
                for node in self.nodes.list_for_session(session.tenant_id, session.id)
                if node.question_id not in set(question_ids)
            ]
            for position, node in enumerate(ordered + remaining, start=1):
                node.position = position
        return self.sessions.bump_question_plan_revision(session)

    def update_coverage(
        self,
        session: Session,
        *,
        dimension_code: DimensionCode,
        covered_fields: set[str],
        critical_fields: frozenset[str],
    ) -> None:
        for node in self.nodes.for_dimension(session.tenant_id, session.id, dimension_code.value):
            coverage = dict(node.answer_coverage_json or {})
            existing = set(coverage.get("covered_fields", []))
            updated = sorted(existing | covered_fields)
            coverage["covered_fields"] = updated
            node.answer_coverage_json = coverage
            expected = set(coverage.get("expected_fields", []))
            if expected and expected.issubset(set(updated)):
                if QuestionNodeStatus(node.status) not in {
                    QuestionNodeStatus.DEFERRED,
                    QuestionNodeStatus.SKIPPED,
                    QuestionNodeStatus.NOT_APPLICABLE,
                }:
                    node.status = QuestionNodeStatus.ENOUGH_INFO.value
            elif node.status == QuestionNodeStatus.NOT_STARTED.value:
                node.status = QuestionNodeStatus.READY.value
        self.nodes.session.flush()

    def recalculate_scope(
        self, session: Session, *, allowed_dimensions: frozenset[DimensionCode]
    ) -> list[str]:
        nodes = self.nodes.list_for_session(session.tenant_id, session.id)
        views = tuple(self._view(node, frozenset()) for node in nodes)
        result = recalculate_for_scope(views, allowed_dimensions=allowed_dimensions)
        to_not_applicable = set(result.to_not_applicable)
        to_not_started = set(result.to_not_started)
        for node in nodes:
            if node.question_id in to_not_applicable:
                node.status = QuestionNodeStatus.NOT_APPLICABLE.value
            elif node.question_id in to_not_started:
                node.status = QuestionNodeStatus.NOT_STARTED.value
        self.nodes.session.flush()
        if to_not_applicable or to_not_started:
            self.sessions.bump_question_plan_revision(session)
        return sorted(set(result.to_not_applicable) | set(result.to_not_started))


_ACTION_REASON: dict[QuestionPlanAction, ReasonCode] = {
    QuestionPlanAction.SKIP: ReasonCode.USER_SKIPPED,
    QuestionPlanAction.DEFER: ReasonCode.USER_DEFERRED,
    QuestionPlanAction.REOPEN: ReasonCode.REOPENED,
    QuestionPlanAction.REORDER: ReasonCode.REORDERED,
}


def reason_code_for_action(action: QuestionPlanAction) -> ReasonCode:
    return _ACTION_REASON[action]
