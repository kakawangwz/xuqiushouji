"""Deterministic conflict detection and resolution (US5, SC-006).

Semantic conflicts are never decided here; see ``conflict_semantic``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from roster_agent.application.dto.api_models import ConflictDto, ResolveConflictRequest
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.presenters import conflict_dto
from roster_agent.domain.conflict.rules import (
    ConflictCandidate,
    ConflictHit,
    detect_conflicts,
)
from roster_agent.domain.enums import (
    ActorType,
    ConflictStatus,
    ConstraintType,
    DimensionCode,
    ReasonCode,
    RequirementStatus,
)
from roster_agent.domain.errors import ResourceNotFound, VersionConflict
from roster_agent.domain.requirement.transitions import ensure_transition
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.conflict import Conflict, ConflictRequirement
from roster_agent.infrastructure.db.models.evidence import Evidence
from roster_agent.infrastructure.db.models.requirement import (
    Requirement,
    RequirementFieldValue,
    RequirementStatusHistory,
)
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.conflict_repository import ConflictRepository
from roster_agent.infrastructure.db.repositories.evidence_repository import EvidenceRepository
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)


class ConflictService:
    def __init__(
        self,
        *,
        conflicts: ConflictRepository,
        requirements: RequirementRepository,
        evidences: EvidenceRepository,
        events: EventService,
        audit: AuditService,
        authz: AuthorizationService,
    ) -> None:
        self.conflicts = conflicts
        self.requirements = requirements
        self.evidences = evidences
        self.events = events
        self.audit = audit
        self.authz = authz

    # -- detection -----------------------------------------------------------
    def detect_for_session(
        self, session: Session, *, changed_requirement_ids: set[uuid.UUID]
    ) -> list[Conflict]:
        rows = self.requirements.field_values_for_session(session.tenant_id, session.id)
        candidates: list[tuple[ConflictCandidate, RequirementFieldValue, Requirement]] = []
        for requirement, field_value in rows:
            candidate = self._candidate(requirement, field_value)
            if candidate is not None:
                candidates.append((candidate, field_value, requirement))
        created: list[Conflict] = []
        for candidate, field_value, owner in candidates:
            if owner.id not in changed_requirement_ids:
                continue
            others = tuple(other for other, _field, other_owner in candidates if other_owner.id != owner.id)
            for hit in detect_conflicts(candidate, others):
                conflict = self._persist_hit(
                    session,
                    hit=hit,
                    owner=owner,
                    owner_field=field_value,
                    other_requirement_id=hit.other.requirement_id,
                )
                if conflict is not None:
                    created.append(conflict)
        if created:
            self.requirements.session.flush()
        return created

    def _candidate(self, requirement: Requirement, value: RequirementFieldValue) -> ConflictCandidate | None:
        scope: dict[str, str] = {}
        raw_scope = value.scope_json or {}
        for key, item in raw_scope.items():
            if key.endswith("_code") and isinstance(item, str | int):
                scope[key] = str(item)
        effective_from = self._as_date(raw_scope.get("effective_from"))
        effective_to = self._as_date(raw_scope.get("effective_to"))
        try:
            dimension = DimensionCode(requirement.dimension_code)
        except ValueError:
            return None
        return ConflictCandidate(
            requirement_id=str(requirement.id),
            version_no=requirement.current_version,
            dimension_code=dimension,
            field_code=value.field_code,
            normalized_value=value.normalized_value_json,
            scope=scope,
            effective_from=effective_from,
            effective_to=effective_to,
            constraint_type=ConstraintType(value.constraint_type),
            evidence_id=str(value.source_extracted_field_id) if value.source_extracted_field_id else None,
        )

    @staticmethod
    def _as_date(value: Any) -> date | None:
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return date.fromisoformat(value[:10])
            except ValueError:
                return None
        return None

    def _persist_hit(
        self,
        session: Session,
        *,
        hit: ConflictHit,
        owner: Requirement,
        owner_field: RequirementFieldValue,
        other_requirement_id: str,
    ) -> Conflict | None:
        participants = {str(owner.id), other_requirement_id}
        if self.conflicts.existing_open_with_rule(
            session.tenant_id, session.id, hit.rule_code, frozenset(participants)
        ):
            return None
        other = self.requirements.get(session.tenant_id, uuid.UUID(other_requirement_id))
        if other is None:
            return None
        conflict = Conflict(
            tenant_id=session.tenant_id,
            session_id=session.id,
            conflict_type=hit.conflict_type.value,
            rule_code=hit.rule_code,
            impact_level=hit.impact_level.value,
            description=hit.description_zh,
            detector_type=hit.detector_type.value,
            status=ConflictStatus.OPEN.value,
            resolution_question=self._resolution_question(hit, owner, other),
        )
        self.conflicts.add(conflict)
        for requirement, version_no, evidence_id in (
            (owner, owner.current_version, self._field_evidence_id(session, owner_field)),
            (
                other,
                other.current_version,
                self._first_evidence_id(session, other),
            ),
        ):
            self.conflicts.add_link(
                ConflictRequirement(
                    tenant_id=session.tenant_id,
                    conflict_id=conflict.id,
                    requirement_id=requirement.id,
                    requirement_version_no=version_no,
                    status_before_conflict=requirement.status,
                    evidence_id=evidence_id,
                )
            )
            self._move_to_conflict(session, requirement)
        self.events.emit(
            session,
            "conflict.created",
            {
                "conflict_id": str(conflict.id),
                "requirement_ids": [str(owner.id), other_requirement_id],
                "status": ConflictStatus.OPEN.value,
                "impact_level": conflict.impact_level,
                "rule_code": conflict.rule_code,
            },
        )
        self.audit.record(
            tenant_id=session.tenant_id,
            actor_user_id=None,
            action="conflict.created",
            resource_type="CONFLICT",
            resource_id=conflict.id,
            after={
                "conflict_type": conflict.conflict_type,
                "impact_level": conflict.impact_level,
                "rule_code": conflict.rule_code,
            },
        )
        return conflict

    def _field_evidence_id(self, session: Session, field_value: RequirementFieldValue) -> uuid.UUID | None:
        if field_value.source_extracted_field_id is None:
            return None
        for evidence in self.evidences.list_for_requirement(session.tenant_id, field_value.requirement_id):
            if evidence.source_extracted_field_id == field_value.source_extracted_field_id:
                return evidence.id
        return None

    def _first_evidence_id(self, session: Session, requirement: Requirement) -> uuid.UUID | None:
        rows: list[Evidence] = self.evidences.list_for_requirement(session.tenant_id, requirement.id)
        return rows[0].id if rows else None

    def _move_to_conflict(self, session: Session, requirement: Requirement) -> None:
        current = RequirementStatus(requirement.status)
        if current is RequirementStatus.CONFLICT:
            return
        if current in {RequirementStatus.RECORDED, RequirementStatus.TO_CLARIFY}:
            # Neither status has a direct edge to CONFLICT; go via TO_CONFIRM.
            ensure_transition(current, RequirementStatus.TO_CONFIRM)
            self.requirements.add_status_history(
                RequirementStatusHistory(
                    tenant_id=session.tenant_id,
                    requirement_id=requirement.id,
                    version_no=requirement.current_version,
                    from_status=current.value,
                    to_status=RequirementStatus.TO_CONFIRM.value,
                    reason_code=ReasonCode.NEEDS_USER_CONFIRMATION.value,
                    actor_type=ActorType.SYSTEM.value,
                )
            )
            requirement.status = RequirementStatus.TO_CONFIRM.value
            current = RequirementStatus.TO_CONFIRM
        ensure_transition(current, RequirementStatus.CONFLICT)
        requirement.status = RequirementStatus.CONFLICT.value
        self.requirements.add_status_history(
            RequirementStatusHistory(
                tenant_id=session.tenant_id,
                requirement_id=requirement.id,
                version_no=requirement.current_version,
                from_status=current.value,
                to_status=RequirementStatus.CONFLICT.value,
                reason_code=ReasonCode.CONFLICT_DETECTED.value,
                actor_type=ActorType.SYSTEM.value,
            )
        )

    @staticmethod
    def _resolution_question(hit: ConflictHit, owner: Requirement, other: Requirement) -> str:
        if hit.impact_level.value == "HIGH":
            return (
                f"{owner.display_no} 与 {other.display_no} 存在高影响冲突，"
                "请确认以哪一条为准，或说明适用范围是否不同。"
            )
        return f"{owner.display_no} 与 {other.display_no} 的描述不一致，请确认应如何合并。"

    # -- read ----------------------------------------------------------------
    def list_for_session(self, principal: Principal, session: Session) -> list[ConflictDto]:
        self.authz.ensure_can_read(principal, session)
        result = []
        for row in self.conflicts.list_for_session(session.tenant_id, session.id):
            result.append(self._dto(session, row))
        return result

    def _dto(self, session: Session, row: Conflict) -> ConflictDto:
        links = self.conflicts.links_for(session.tenant_id, row.id)
        dto = conflict_dto(row, links)
        for participant in dto.participants:
            requirement = self.requirements.get(session.tenant_id, uuid.UUID(participant.requirement_id))
            if requirement is not None:
                version = self.requirements.current_version(session.tenant_id, requirement.id)
                participant.display_no = requirement.display_no
                participant.title = version.title if version else ""
        return dto

    def get_for_principal(self, principal: Principal, conflict_id: uuid.UUID) -> ConflictDto:
        conflict = self.conflicts.get(principal.tenant_id, conflict_id)
        if conflict is None:
            raise ResourceNotFound("Conflict not found")
        session = self.conflicts.session.get(Session, conflict.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        return self._dto(session, conflict)

    # -- resolution ----------------------------------------------------------
    def resolve(
        self,
        principal: Principal,
        conflict_id: uuid.UUID,
        request: ResolveConflictRequest,
        *,
        request_id: str | None = None,
    ) -> ConflictDto:
        conflict = self.conflicts.get(principal.tenant_id, conflict_id)
        if conflict is None:
            raise ResourceNotFound("Conflict not found")
        session = self.conflicts.session.get(Session, conflict.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_write(principal, session)
        if conflict.status == ConflictStatus.RESOLVED.value:
            return self._dto(session, conflict)
        links = self.conflicts.links_for(principal.tenant_id, conflict.id)
        for link in links:
            expected = request.expected_versions.get(str(link.requirement_id))
            requirement = self.requirements.get(principal.tenant_id, link.requirement_id)
            if requirement is None:
                continue
            if expected is not None and requirement.current_version != expected:
                raise VersionConflict(
                    "Requirement version changed before the conflict could be resolved",
                    details={
                        "requirement_id": str(requirement.id),
                        "expected": expected,
                        "actual": requirement.current_version,
                    },
                )
        resolved_at = datetime.now(UTC)
        for link in links:
            requirement = self.requirements.get(principal.tenant_id, link.requirement_id)
            if requirement is None:
                continue
            previous = RequirementStatus(link.status_before_conflict)
            target = (
                RequirementStatus.TO_CLARIFY
                if previous is RequirementStatus.TO_CLARIFY
                else RequirementStatus.TO_CONFIRM
            )
            ensure_transition(RequirementStatus(requirement.status), target)
            requirement.status = target.value
            self.requirements.add_status_history(
                RequirementStatusHistory(
                    tenant_id=principal.tenant_id,
                    requirement_id=requirement.id,
                    version_no=requirement.current_version,
                    from_status=RequirementStatus.CONFLICT.value,
                    to_status=target.value,
                    reason_code=ReasonCode.CONFLICT_RESOLVED.value,
                    actor_type=ActorType.USER.value,
                    actor_user_id=principal.user_id,
                )
            )
        conflict.status = ConflictStatus.RESOLVED.value
        conflict.resolution_summary = request.resolution_summary
        conflict.resolved_by = principal.user_id
        conflict.resolved_at = resolved_at
        self.conflicts.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="conflict.resolved",
            resource_type="CONFLICT",
            resource_id=conflict.id,
            request_id=request_id,
            before={"status": ConflictStatus.OPEN.value},
            after={"status": ConflictStatus.RESOLVED.value},
        )
        self.events.emit(
            session,
            "conflict.resolved",
            {
                "conflict_id": str(conflict.id),
                "resolution_summary": request.resolution_summary[:500],
            },
        )
        return self._dto(session, conflict)

    # -- worker helpers ------------------------------------------------------
    def open_high_conflict(self, session: Session) -> tuple[Conflict, list[ConflictRequirement]] | None:
        for conflict in self.conflicts.open_conflicts(session.tenant_id, session.id):
            if conflict.impact_level == "HIGH" and conflict.resolution_question:
                return conflict, self.conflicts.links_for(session.tenant_id, conflict.id)
        return None

    def open_conflict_question(self, session: Session) -> str | None:
        found = self.open_high_conflict(session)
        return found[0].resolution_question if found is not None else None
