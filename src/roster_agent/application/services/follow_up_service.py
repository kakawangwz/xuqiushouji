"""Follow-up items for missing authority sources and external confirmations (FR-020)."""

from __future__ import annotations

import uuid

from roster_agent.application.dto.api_models import FollowUpDto, UpdateFollowUpRequest
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.presenters import follow_up_dto
from roster_agent.domain.enums import AuthorityStatus, FollowUpStatus, FollowUpType
from roster_agent.domain.errors import DomainError, ResourceNotFound, VersionConflict
from roster_agent.domain.requirement.policies import is_policy_related
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.evidence import FollowUp
from roster_agent.infrastructure.db.models.requirement import Requirement
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.evidence_repository import FollowUpRepository
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)


class FollowUpService:
    def __init__(
        self,
        *,
        follow_ups: FollowUpRepository,
        requirements: RequirementRepository,
        authz: AuthorizationService,
    ) -> None:
        self.follow_ups = follow_ups
        self.requirements = requirements
        self.authz = authz

    def ensure_authority_follow_up(self, session: Session, requirement: Requirement) -> FollowUp | None:
        """A policy-sensitive requirement without a source gets one OPEN follow-up.

        The requirement's handling status is deliberately unchanged: the item is
        still collectable and confirmable, it simply cannot become
        ``AUTHORIZED_VERIFIED`` without a POLICY_VERIFIER.
        """
        from roster_agent.domain.enums import DimensionCode, RequirementType

        if not is_policy_related(
            requirement_type=RequirementType(requirement.requirement_type),
            dimension_code=DimensionCode(requirement.dimension_code),
        ):
            return None
        if AuthorityStatus(requirement.authority_status) is not AuthorityStatus.TO_VERIFY:
            return None
        existing = self.follow_ups.open_for_requirement(session.tenant_id, requirement.id)
        if any(item.follow_up_type == FollowUpType.AUTHORITY_SOURCE.value for item in existing):
            return None
        follow_up = FollowUp(
            tenant_id=session.tenant_id,
            requirement_id=requirement.id,
            follow_up_type=FollowUpType.AUTHORITY_SOURCE.value,
            todo=(
                f"请提供 {requirement.display_no} 所依据的制度名称、文号、版本与条款；"
                "制度依据仅以文本引用记录，不上传文件。"
            ),
            responsible_role="POLICY_VERIFIER",
            status=FollowUpStatus.OPEN.value,
        )
        return self.follow_ups.add(follow_up)

    def ensure_external_confirmation(
        self, session: Session, requirement: Requirement, *, role: str | None
    ) -> FollowUp:
        existing = self.follow_ups.open_for_requirement(session.tenant_id, requirement.id)
        for item in existing:
            if item.follow_up_type == FollowUpType.EXTERNAL_CONFIRMATION.value:
                return item
        follow_up = FollowUp(
            tenant_id=session.tenant_id,
            requirement_id=requirement.id,
            follow_up_type=FollowUpType.EXTERNAL_CONFIRMATION.value,
            todo=f"{requirement.display_no} 需要外部角色确认后继续。",
            responsible_role=role,
            status=FollowUpStatus.OPEN.value,
        )
        return self.follow_ups.add(follow_up)

    def ensure_for_type(
        self,
        session: Session,
        requirement: Requirement,
        *,
        follow_up_type: FollowUpType,
        todo: str | None = None,
        responsible_role: str | None = None,
    ) -> FollowUp:
        """Create or reuse an OPEN follow-up of the requested type."""
        for item in self.follow_ups.open_for_requirement(session.tenant_id, requirement.id):
            if item.follow_up_type == follow_up_type.value:
                return item
        follow_up = FollowUp(
            tenant_id=session.tenant_id,
            requirement_id=requirement.id,
            follow_up_type=follow_up_type.value,
            todo=todo or f"{requirement.display_no} 需要处理 {follow_up_type.value}。",
            responsible_role=responsible_role,
            status=FollowUpStatus.OPEN.value,
        )
        return self.follow_ups.add(follow_up)

    def open_for_type(
        self, tenant_id: uuid.UUID, requirement_id: uuid.UUID, follow_up_type: FollowUpType
    ) -> list[FollowUp]:
        return [
            item
            for item in self.follow_ups.open_for_requirement(tenant_id, requirement_id)
            if item.follow_up_type == follow_up_type.value
        ]

    def update_status_for_type(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        *,
        follow_up_type: FollowUpType,
        target_status: FollowUpStatus,
    ) -> list[FollowUp]:
        requirement = self.requirements.get(principal.tenant_id, requirement_id)
        if requirement is None:
            raise ResourceNotFound("Requirement not found")
        session = self.follow_ups.session.get(Session, requirement.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_write(principal, session)
        rows = self.open_for_type(principal.tenant_id, requirement_id, follow_up_type)
        for row in rows:
            row.status = target_status.value
        self.follow_ups.session.flush()
        return rows

    # -- read ----------------------------------------------------------------
    def list_for_session(
        self, principal: Principal, session: Session, *, statuses: tuple[str, ...] | None = None
    ) -> list[FollowUpDto]:
        self.authz.ensure_can_read(principal, session)
        rows = self.follow_ups.list_for_session(session.tenant_id, session.id, statuses=statuses)
        display_numbers = {
            requirement.id: requirement.display_no
            for requirement in self.requirements.list_for_session(session.tenant_id, session.id)
        }
        return [
            follow_up_dto(row, requirement_display_no=display_numbers.get(row.requirement_id)) for row in rows
        ]

    # -- update --------------------------------------------------------------
    def update(
        self,
        principal: Principal,
        follow_up_id: uuid.UUID,
        request: UpdateFollowUpRequest,
        *,
        request_id: str | None = None,
    ) -> FollowUpDto:
        follow_up = self.follow_ups.get(principal.tenant_id, follow_up_id)
        if follow_up is None:
            raise ResourceNotFound("Follow-up not found")
        requirement = self.requirements.get(principal.tenant_id, follow_up.requirement_id)
        if requirement is None:
            raise ResourceNotFound("Requirement not found")
        session = self.follow_ups.session.get(Session, requirement.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_write(principal, session)
        if follow_up.status != request.expected_status.value:
            raise VersionConflict(
                "Follow-up status changed; re-check before updating",
                details={"expected": request.expected_status.value, "actual": follow_up.status},
            )
        if request.status is not None:
            if follow_up.status in {
                FollowUpStatus.RESOLVED.value,
                FollowUpStatus.CANCELLED.value,
            }:
                raise DomainError("Follow-up is already in a terminal state")
            follow_up.status = request.status.value
        if request.responsible_role is not None:
            follow_up.responsible_role = request.responsible_role
        if request.owner_user_id is not None:
            follow_up.owner_user_id = uuid.UUID(str(request.owner_user_id))
        if request.due_date is not None:
            follow_up.due_date = request.due_date
        if request.dependency_material is not None:
            follow_up.dependency_material = request.dependency_material
        self.follow_ups.session.flush()
        return follow_up_dto(follow_up, requirement_display_no=requirement.display_no)
