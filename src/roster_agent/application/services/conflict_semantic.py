"""Semantic conflict candidates.

A model may *suggest* that two requirements look contradictory.  The adapter
only ever creates a review candidate for a human -- it never changes requirement
status, never resolves anything and never feeds the deterministic high-risk
suite (SC-006 counts deterministic detection only).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select

from roster_agent.domain.enums import DetectorType, ImpactLevel
from roster_agent.domain.errors import DomainError
from roster_agent.infrastructure.db.models.requirement import Requirement
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.conflict_repository import ConflictRepository


@dataclass(frozen=True, slots=True)
class SemanticCandidate:
    conflict_type: str
    impact_level: ImpactLevel
    description: str
    requirement_ids: tuple[str, ...]


class SemanticConflictAdapter:
    detector_type = DetectorType.SEMANTIC

    def __init__(self, conflicts: ConflictRepository) -> None:
        self.conflicts = conflicts

    def create_review_candidate(self, session: Session, candidate: SemanticCandidate) -> dict[str, str]:
        """Validate and return a review payload.  Nothing is persisted as a conflict."""
        if len(candidate.requirement_ids) < 2:
            raise DomainError("A semantic conflict needs at least two requirements")
        rows = self.conflicts.session.execute(
            select(Requirement.id).where(
                Requirement.tenant_id == session.tenant_id,
                Requirement.session_id == session.id,
                Requirement.id.in_([uuid.UUID(rid) for rid in candidate.requirement_ids]),
            )
        ).scalars()
        known = {str(item) for item in rows}
        unknown = set(candidate.requirement_ids) - known
        if unknown:
            raise DomainError(
                "Semantic candidate references unknown requirements",
                details={"unknown": sorted(unknown)},
            )
        return {
            "status": "PENDING_REVIEW",
            "detector_type": self.detector_type.value,
            "conflict_type": candidate.conflict_type,
            "impact_level": candidate.impact_level.value,
            "description": candidate.description,
            "requirement_ids": ",".join(candidate.requirement_ids),
            "review_id": str(uuid.uuid4()),
        }
