"""Requirement ledger: capture, versioning, confirmation, withdrawal, status.

Invariants enforced here:
  * every version is append-only; history rows are never updated;
  * confirmation binds ``requirement_id + version_no + actor + method``;
  * confirmation never changes ``authority_status``;
  * no code path auto-confirms (only :meth:`confirm`, called by an explicit API);
  * conflicts, status and authority status stay three separate attributes.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from roster_agent.application.dto.api_models import (
    AuthorityVerificationRequest,
    ConfirmRequirementRequest,
    PatchRequirementRequest,
    RequirementDetailDto,
    RequirementStats,
    RequirementSummaryDto,
    RequirementVersionDto,
    StatusCommandRequest,
    WithdrawRequirementRequest,
)
from roster_agent.application.services.authorization import AuthorizationService
from roster_agent.application.services.event_service import EventService
from roster_agent.application.services.evidence_service import EvidenceService
from roster_agent.application.services.field_display import format_field_value
from roster_agent.application.services.presenters import (
    requirement_detail,
    requirement_summary,
)
from roster_agent.application.services.source_quote import select_source_quote
from roster_agent.domain.catalog import FieldCatalog, get_catalog
from roster_agent.domain.enums import (
    ActorType,
    AuthorityStatus,
    ChangeType,
    ConfirmationMethod,
    ConflictStatus,
    ConstraintType,
    DimensionCode,
    FieldStatus,
    PriorityStatus,
    ReasonCode,
    RequirementStatus,
    RequirementType,
    RoleCode,
)
from roster_agent.domain.errors import DomainError, ResourceNotFound, VersionConflict
from roster_agent.domain.requirement.policies import (
    allows_user_statement_confirmation,
    ensure_authority_status_untouched_by_confirmation,
    initial_authority_status,
)
from roster_agent.domain.requirement.transitions import (
    ACTIVE_STATUSES,
    classify_initial_status,
    ensure_transition,
    ensure_user_command_status,
)
from roster_agent.infrastructure.audit.audit_service import AuditService
from roster_agent.infrastructure.auth.principal import Principal
from roster_agent.infrastructure.db.models.analysis import ExtractedField, MessageAnalysis
from roster_agent.infrastructure.db.models.conflict import Conflict, ConflictRequirement
from roster_agent.infrastructure.db.models.message import Message
from roster_agent.infrastructure.db.models.requirement import (
    AuthorityVerification,
    Requirement,
    RequirementConfirmation,
    RequirementFieldValue,
    RequirementStatusHistory,
    RequirementVersion,
)
from roster_agent.infrastructure.db.models.session import Session
from roster_agent.infrastructure.db.repositories.conflict_repository import ConflictRepository
from roster_agent.infrastructure.db.repositories.evidence_repository import (
    EvidenceRepository,
    FollowUpRepository,
)
from roster_agent.infrastructure.db.repositories.requirement_repository import (
    RequirementRepository,
)


@dataclass(frozen=True, slots=True)
class Discrepancy:
    """A same-field update whose new value differs from the current version."""

    field_code: str
    old_value: Any
    new_value: Any
    status_before: RequirementStatus


@dataclass(slots=True)
class CaptureResult:
    requirement: Requirement
    discrepancies: tuple[Discrepancy, ...] = ()
    status_before: RequirementStatus | None = None


class RequirementService:
    def __init__(
        self,
        *,
        requirements: RequirementRepository,
        evidences: EvidenceRepository,
        follow_ups: FollowUpRepository,
        conflicts: ConflictRepository | None,
        evidence_service: EvidenceService,
        events: EventService,
        audit: AuditService,
        authz: AuthorizationService,
        catalog: FieldCatalog | None = None,
    ) -> None:
        self.requirements = requirements
        self.evidences = evidences
        self.follow_ups = follow_ups
        self.conflicts = conflicts
        self.evidence_service = evidence_service
        self.events = events
        self.audit = audit
        self.authz = authz
        self.catalog = catalog or get_catalog()

    # =====================================================================
    # Capture (US1)
    # =====================================================================
    def capture_dimension(
        self,
        *,
        session: Session,
        message: Message,
        analysis: MessageAnalysis,
        fields: list[ExtractedField],
        target: Requirement | None = None,
    ) -> Requirement:
        return self.capture_dimension_with_discrepancies(
            session=session,
            message=message,
            analysis=analysis,
            fields=fields,
            target=target,
        ).requirement

    def capture_dimension_with_discrepancies(
        self,
        *,
        session: Session,
        message: Message,
        analysis: MessageAnalysis,
        fields: list[ExtractedField],
        target: Requirement | None = None,
    ) -> CaptureResult:
        if not fields:
            raise DomainError("No fields supplied for capture")
        dimension = DimensionCode(fields[0].dimension_code)
        if any(field.dimension_code != dimension.value for field in fields):
            raise DomainError("A capture group must belong to one dimension")
        if target is not None:
            self._ensure_capture_target(session, dimension, target)
            return self._append_from_fields(session, message, analysis, target, fields)
        existing = self._find_overlapping(session, dimension, fields)
        if existing is not None:
            return self._append_from_fields(session, message, analysis, existing, fields)
        return CaptureResult(
            requirement=self._create_new(session, message, analysis, dimension, fields),
        )

    def auto_confirm_user_statement(
        self,
        *,
        session: Session,
        message: Message,
        requirement: Requirement,
        has_discrepancy: bool = False,
    ) -> bool:
        """Confirm a directly user-stated PAIN_POINT/GOAL without a separate click.

        The user's own message is the evidence.  The method never runs for
        normative/policy-sensitive types, ambiguous fields, conflicts or
        discrepancy updates.
        """
        actor = message.actor_user_id
        version_no = requirement.current_version
        values = self.requirements.field_values(session.tenant_id, requirement.id, version_no)
        if not allows_user_statement_confirmation(
            requirement_type=RequirementType(requirement.requirement_type),
            status=RequirementStatus(requirement.status),
            field_statuses=tuple(value.field_status for value in values),
            has_discrepancy=has_discrepancy,
            actor_present=actor is not None,
        ):
            return False
        assert actor is not None
        if self.requirements.confirmation(session.tenant_id, requirement.id, version_no) is not None:
            return True

        before_authority = requirement.authority_status
        self.requirements.add_confirmation(
            RequirementConfirmation(
                tenant_id=session.tenant_id,
                requirement_id=requirement.id,
                version_no=version_no,
                confirmed_by=actor,
                confirmation_method=ConfirmationMethod.USER_STATEMENT.value,
                confirmation_note="用户原话直接采用",
            )
        )
        self.evidence_service.for_confirmation(
            tenant_id=session.tenant_id,
            requirement_id=requirement.id,
            version_no=version_no,
            confirmed_by=actor,
            note="用户原话直接采用",
        )
        self.requirements.add_status_history(
            RequirementStatusHistory(
                tenant_id=session.tenant_id,
                requirement_id=requirement.id,
                version_no=version_no,
                from_status=RequirementStatus.TO_CONFIRM.value,
                to_status=RequirementStatus.CONFIRMED.value,
                reason_code=ReasonCode.USER_STATED.value,
                actor_type=ActorType.USER.value,
                actor_user_id=actor,
                source_message_id=message.id,
            )
        )
        requirement.status = RequirementStatus.CONFIRMED.value
        assert requirement.authority_status == before_authority
        self.requirements.session.flush()
        self.audit.record(
            tenant_id=session.tenant_id,
            actor_user_id=actor,
            action="requirement.auto_confirmed",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            after={
                "display_no": requirement.display_no,
                "version_no": version_no,
                "confirmation_method": ConfirmationMethod.USER_STATEMENT.value,
            },
        )
        self.events.emit(
            session,
            "requirement.confirmed",
            {
                "requirement_id": str(requirement.id),
                "display_no": requirement.display_no,
                "version_no": version_no,
                "confirmed_by": str(actor),
            },
        )
        return True

    @staticmethod
    def _ensure_capture_target(session: Session, dimension: DimensionCode, target: Requirement) -> None:
        if (
            target.tenant_id != session.tenant_id
            or target.session_id != session.id
            or target.dimension_code != dimension.value
            or RequirementStatus(target.status) not in ACTIVE_STATUSES
        ):
            raise DomainError(
                "Capture target is not an active requirement of this session and dimension",
                details={
                    "target_requirement_id": str(target.id),
                    "target_dimension": target.dimension_code,
                    "target_status": target.status,
                    "expected_dimension": dimension.value,
                },
            )

    def resolve_capture_target(
        self,
        session: Session,
        *,
        dimension: DimensionCode,
        display_nos: tuple[str, ...],
        fields: list[ExtractedField],
    ) -> Requirement | None:
        """Resolve the requirement a chat modification applies to.

        Technical solution 13.2: prefer the proposal's displayed reference; if
        it is absent, accept a *unique* active requirement of the same
        dimension that carries one of the modified field codes and whose scope
        does not contradict the incoming scope.  Anything ambiguous returns
        ``None`` so the caller creates a new candidate instead of guessing.
        """
        candidates = [
            requirement
            for requirement in self.requirements.list_for_session(
                session.tenant_id, session.id, dimensions=(dimension.value,)
            )
            if RequirementStatus(requirement.status) in ACTIVE_STATUSES
        ]
        referenced = [row for row in candidates if row.display_no in set(display_nos)]
        if referenced:
            # More than one reference for the same dimension is ambiguous.
            return referenced[0] if len(referenced) == 1 else None
        incoming_codes = {field.field_code for field in fields}
        incoming_scopes = [field.scope_json or {} for field in fields]
        derived: list[Requirement] = []
        for candidate in candidates:
            version = self.requirements.current_version(session.tenant_id, candidate.id)
            if version is None:
                continue
            values = self.requirements.field_values(session.tenant_id, candidate.id, version.version_no)
            if not any(value.field_code in incoming_codes for value in values):
                continue
            if not any(
                self._scopes_compatible(value.scope_json or {}, incoming)
                for value in values
                for incoming in incoming_scopes
            ):
                continue
            derived.append(candidate)
        return derived[0] if len(derived) == 1 else None

    @staticmethod
    def _scopes_compatible(existing: dict[str, Any], incoming: dict[str, Any]) -> bool:
        """Missing keys are unknown; a shared key with a different value contradicts."""
        for key, value in existing.items():
            if key not in incoming:
                continue
            other = incoming[key]
            if value in (None, "") or other in (None, ""):
                continue
            if str(value) != str(other):
                return False
        return True

    _FREE_TEXT_GOAL_CODES = frozenset({"pain_point", "goal_summary", "current_process_step"})

    def _find_overlapping(
        self, session: Session, dimension: DimensionCode, fields: list[ExtractedField]
    ) -> Requirement | None:
        # Free-text pain points/goals have no reliable identity when scope is
        # empty; merging them would silently overwrite the earlier item.  Only
        # an explicit MODIFY target may append to an existing free-text item.
        if any(field.field_code in self._FREE_TEXT_GOAL_CODES for field in fields) and all(
            not self._scope_key(field.scope_json or {}) for field in fields
        ):
            return None
        incoming_scopes = {self._scope_key(field.scope_json or {}) for field in fields}
        for candidate in self.requirements.list_for_session(
            session.tenant_id, session.id, dimensions=(dimension.value,)
        ):
            if RequirementStatus(candidate.status) not in ACTIVE_STATUSES:
                continue
            version = self.requirements.current_version(session.tenant_id, candidate.id)
            if version is None:
                continue
            existing_values = self.requirements.field_values(
                session.tenant_id, candidate.id, version.version_no
            )
            existing_scopes = {self._scope_key(row.scope_json or {}) for row in existing_values}
            if existing_scopes & incoming_scopes:
                return candidate
        return None

    @staticmethod
    def _scope_key(scope: dict[str, Any]) -> tuple[str, ...]:
        return tuple(
            sorted(
                f"{key}={value}"
                for key, value in scope.items()
                if key.endswith("_code") and value not in (None, "")
            )
        )

    def _derive_type(self, fields: list[ExtractedField]) -> RequirementType:
        codes = {field.field_code for field in fields}
        if "pain_point" in codes:
            return RequirementType.PAIN_POINT
        if "goal_summary" in codes:
            return RequirementType.GOAL
        if any(field.constraint_type == ConstraintType.HARD.value for field in fields):
            return RequirementType.BUSINESS_RULE
        if "approver_role" in codes or "permission_rule" in codes:
            return RequirementType.PERMISSION
        if "source_system" in codes or "integration_direction" in codes:
            return RequirementType.INTEGRATION
        if "report_name" in codes or "metric_definition" in codes:
            return RequirementType.REPORT
        return RequirementType.FUNCTIONAL

    def _title(self, dimension: DimensionCode, fields: list[ExtractedField]) -> str:
        primary = fields[0]
        definition = self.catalog.get(primary.field_code) if primary.field_code in self.catalog else None
        label = definition.label_zh if definition else primary.field_code
        scope = primary.scope_json or {}
        prefix = " ".join(str(scope[key]) for key in ("org_unit_label", "shift_label") if scope.get(key))
        value = (
            format_field_value(
                normalized_value=primary.normalized_value_json,
                raw_value=primary.raw_value_json,
                raw_text=primary.raw_text,
                value_type=primary.value_type,
                unit_code=primary.unit_code,
            )
            or primary.field_status
        )
        title = f"{prefix} {label}：{value}".strip()
        return title[:300]

    def _create_new(
        self,
        session: Session,
        message: Message,
        analysis: MessageAnalysis,
        dimension: DimensionCode,
        fields: list[ExtractedField],
    ) -> Requirement:
        requirement_type = self._derive_type(fields)
        authority_status = initial_authority_status(
            requirement_type=requirement_type, dimension_code=dimension
        )
        has_ambiguity = any(field.field_status == FieldStatus.TO_CLARIFY.value for field in fields)
        status = classify_initial_status(
            field_count=len(fields), has_ambiguity=has_ambiguity, has_conflict=False
        )
        requirement = Requirement(
            tenant_id=session.tenant_id,
            session_id=session.id,
            display_no=self.requirements.next_display_no(session.tenant_id, session.id),
            requirement_type=requirement_type.value,
            status=status.value,
            authority_status=authority_status.value,
            dimension_code=dimension.value,
            current_version=1,
            created_by=message.actor_user_id or session.created_by,
        )
        self.requirements.add(requirement)
        title = self._title(dimension, fields)
        version = RequirementVersion(
            tenant_id=session.tenant_id,
            requirement_id=requirement.id,
            version_no=1,
            title=title,
            description=self._description(fields),
            scope_json=fields[0].scope_json or {},
            constraint_type=self._constraint(fields),
            priority=self._priority(fields),
            # AI-proposed priority stays a suggestion until a human confirms it.
            priority_status=PriorityStatus.AI_SUGGESTED.value,
            content_snapshot_json=self._snapshot(title, fields),
            change_type=ChangeType.CREATED.value,
            source_message_id=message.id,
            changed_by=message.actor_user_id,
        )
        self.requirements.add_version(version)
        self._write_field_values(requirement, version.version_no, fields)
        for field in fields:
            self.evidence_service.for_extracted_field(
                requirement_id=requirement.id,
                requirement_version_no=version.version_no,
                message=message,
                analysis=analysis,
                field=field,
            )
        self.evidence_service.for_ai_suggestion(
            tenant_id=session.tenant_id,
            requirement_id=requirement.id,
            version_no=version.version_no,
            analysis_id=analysis.id,
            message_id=message.id,
        )
        self.requirements.add_status_history(
            RequirementStatusHistory(
                tenant_id=session.tenant_id,
                requirement_id=requirement.id,
                version_no=version.version_no,
                from_status=None,
                to_status=status.value,
                reason_code=(
                    ReasonCode.FIELDS_INCOMPLETE.value
                    if status is RequirementStatus.TO_CLARIFY
                    else ReasonCode.NEEDS_USER_CONFIRMATION.value
                    if status is RequirementStatus.TO_CONFIRM
                    else ReasonCode.INITIAL_RECORD.value
                ),
                actor_type=ActorType.AGENT.value,
                actor_user_id=message.actor_user_id,
                source_message_id=message.id,
            )
        )
        self.audit.record(
            tenant_id=session.tenant_id,
            actor_user_id=message.actor_user_id,
            action="requirement.created",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            after={
                "display_no": requirement.display_no,
                "requirement_type": requirement.requirement_type,
                "status": requirement.status,
                "authority_status": requirement.authority_status,
                "version_no": version.version_no,
            },
        )
        self.events.emit(
            session,
            "requirement.created",
            {
                "requirement_id": str(requirement.id),
                "display_no": requirement.display_no,
                "version_no": version.version_no,
            },
        )
        return requirement

    def _append_from_fields(
        self,
        session: Session,
        message: Message,
        analysis: MessageAnalysis,
        requirement: Requirement,
        fields: list[ExtractedField],
    ) -> CaptureResult:
        current_no = requirement.current_version
        existing = self.requirements.field_values(session.tenant_id, requirement.id, current_no)
        old_status = RequirementStatus(requirement.status)
        discrepancies = self._discrepancies(existing, fields, old_status)
        replace_codes = {field.field_code for field in fields}
        carried = [row for row in existing if row.field_code not in replace_codes]
        new_version_no = current_no + 1
        previous = self.requirements.current_version(session.tenant_id, requirement.id)
        title = self._title(DimensionCode(requirement.dimension_code), fields)
        merged_snapshot = self._merge_snapshot(previous, title, fields, carried)
        new_status = old_status
        if old_status is RequirementStatus.CONFIRMED:
            # New information invalidates a previous confirmation.
            new_status = RequirementStatus.TO_CONFIRM
        elif old_status in {RequirementStatus.TO_CLARIFY, RequirementStatus.RECORDED}:
            new_status = classify_initial_status(
                field_count=len(carried) + len(fields), has_ambiguity=False, has_conflict=False
            )
        version = RequirementVersion(
            tenant_id=session.tenant_id,
            requirement_id=requirement.id,
            version_no=new_version_no,
            title=title,
            description=self._description(fields),
            scope_json=(fields[0].scope_json or (previous.scope_json if previous else {})),
            constraint_type=self._constraint(fields),
            priority=self._priority(fields) or (previous.priority if previous else None),
            priority_status=(
                PriorityStatus.AI_SUGGESTED.value
                if self._priority(fields)
                else (previous.priority_status if previous else PriorityStatus.AI_SUGGESTED.value)
            ),
            content_snapshot_json=merged_snapshot,
            change_type=ChangeType.UPDATED.value,
            change_reason="新消息补充/修改",
            source_message_id=message.id,
            changed_by=message.actor_user_id,
        )
        self.requirements.add_version(version)
        for row in carried:
            self.requirements.add_field_value(
                RequirementFieldValue(
                    tenant_id=session.tenant_id,
                    requirement_id=requirement.id,
                    version_no=new_version_no,
                    field_code=row.field_code,
                    ordinal=row.ordinal,
                    raw_value_json=row.raw_value_json,
                    normalized_value_json=row.normalized_value_json,
                    value_type=row.value_type,
                    unit_code=row.unit_code,
                    constraint_type=row.constraint_type,
                    scope_json=row.scope_json,
                    source_extracted_field_id=row.source_extracted_field_id,
                    field_status=row.field_status,
                )
            )
        self._write_field_values(requirement, new_version_no, fields)
        for field in fields:
            self.evidence_service.for_extracted_field(
                requirement_id=requirement.id,
                requirement_version_no=new_version_no,
                message=message,
                analysis=analysis,
                field=field,
            )
        requirement.current_version = new_version_no
        requirement.status = new_status.value
        if new_status is not old_status:
            ensure_transition(old_status, new_status)
            self.requirements.add_status_history(
                RequirementStatusHistory(
                    tenant_id=session.tenant_id,
                    requirement_id=requirement.id,
                    version_no=new_version_no,
                    from_status=old_status.value,
                    to_status=new_status.value,
                    reason_code=ReasonCode.SUPERSEDED.value,
                    actor_type=ActorType.AGENT.value,
                    actor_user_id=message.actor_user_id,
                    source_message_id=message.id,
                )
            )
        self.requirements.session.flush()
        self.audit.record(
            tenant_id=session.tenant_id,
            actor_user_id=message.actor_user_id,
            action="requirement.updated",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            before={"version_no": current_no, "status": old_status.value},
            after={"version_no": new_version_no, "status": new_status.value},
        )
        self.events.emit(
            session,
            "requirement.updated",
            {
                "requirement_id": str(requirement.id),
                "display_no": requirement.display_no,
                "version_no": new_version_no,
                "changed_fields": sorted(replace_codes),
            },
        )
        return CaptureResult(
            requirement=requirement,
            discrepancies=tuple(discrepancies),
            status_before=old_status,
        )

    @staticmethod
    def _discrepancies(
        existing: list[RequirementFieldValue],
        fields: list[ExtractedField],
        status_before: RequirementStatus,
    ) -> list[Discrepancy]:
        by_code = {row.field_code: row for row in existing}
        result: list[Discrepancy] = []
        for field in fields:
            row = by_code.get(field.field_code)
            if row is None:
                continue
            if not RequirementService._scopes_compatible(row.scope_json or {}, field.scope_json or {}):
                continue
            if row.normalized_value_json == field.normalized_value_json:
                continue
            result.append(
                Discrepancy(
                    field_code=field.field_code,
                    old_value=row.normalized_value_json,
                    new_value=field.normalized_value_json,
                    status_before=status_before,
                )
            )
        return result

    @staticmethod
    def _description(fields: list[ExtractedField]) -> str:
        lines = []
        for field in fields:
            value = format_field_value(
                normalized_value=field.normalized_value_json,
                raw_value=field.raw_value_json,
                raw_text=field.raw_text,
                value_type=field.value_type,
                unit_code=field.unit_code,
            )
            lines.append(f"{field.field_code}: {value or field.field_status}")
        return "\n".join(lines)[:20000]

    @staticmethod
    def _constraint(fields: list[ExtractedField]) -> str:
        if any(field.constraint_type == ConstraintType.HARD.value for field in fields):
            return ConstraintType.HARD.value
        if all(field.constraint_type == ConstraintType.SOFT.value for field in fields):
            return ConstraintType.SOFT.value
        return ConstraintType.UNDETERMINED.value

    @staticmethod
    def _priority(fields: list[ExtractedField]) -> str | None:
        for field in fields:
            if field.field_code == "priority" and field.normalized_value_json:
                return str(field.normalized_value_json)
        return None

    @staticmethod
    def _snapshot(title: str, fields: list[ExtractedField]) -> dict[str, Any]:
        return {
            "title": title,
            "fields": [
                {
                    "field_code": field.field_code,
                    "value": field.normalized_value_json,
                    "unit_code": field.unit_code,
                    "scope": field.scope_json,
                    "constraint_type": field.constraint_type,
                    "field_status": field.field_status,
                }
                for field in fields
            ],
        }

    def _merge_snapshot(
        self,
        previous: RequirementVersion | None,
        title: str,
        fields: list[ExtractedField],
        carried: list[RequirementFieldValue],
    ) -> dict[str, Any]:
        merged: list[dict[str, Any]] = [
            {
                "field_code": row.field_code,
                "value": row.normalized_value_json,
                "unit_code": row.unit_code,
                "scope": row.scope_json,
                "constraint_type": row.constraint_type,
                "field_status": row.field_status,
            }
            for row in carried
        ]
        merged.extend(self._snapshot(title, fields)["fields"])
        payload = dict(previous.content_snapshot_json or {}) if previous else {}
        payload.update({"title": title, "fields": merged})
        return payload

    def _write_field_values(
        self, requirement: Requirement, version_no: int, fields: list[ExtractedField]
    ) -> None:
        for ordinal, field in enumerate(fields):
            self.requirements.add_field_value(
                RequirementFieldValue(
                    tenant_id=requirement.tenant_id,
                    requirement_id=requirement.id,
                    version_no=version_no,
                    field_code=field.field_code,
                    ordinal=ordinal,
                    raw_value_json=field.raw_value_json,
                    normalized_value_json=field.normalized_value_json,
                    value_type=field.value_type,
                    unit_code=field.unit_code,
                    constraint_type=field.constraint_type,
                    scope_json=field.scope_json or {},
                    source_extracted_field_id=field.id,
                    field_status=field.field_status,
                )
            )

    # =====================================================================
    # User actions (US2)
    # =====================================================================
    def _load(self, principal: Principal, requirement_id: uuid.UUID) -> tuple[Requirement, Session]:
        requirement = self.requirements.get(principal.tenant_id, requirement_id)
        if requirement is None:
            raise ResourceNotFound("Requirement not found")
        session = self.requirements.session.get(Session, requirement.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_read(principal, session)
        return requirement, session

    def _load_for_write(self, principal: Principal, requirement_id: uuid.UUID) -> tuple[Requirement, Session]:
        requirement = self.requirements.lock(principal.tenant_id, requirement_id)
        if requirement is None:
            raise ResourceNotFound("Requirement not found")
        session = self.requirements.session.get(Session, requirement.session_id)
        if session is None:
            raise ResourceNotFound("Session not found")
        self.authz.ensure_can_write(principal, session)
        return requirement, session

    def update(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        request: PatchRequirementRequest,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> Requirement:
        requirement, session = self._load_for_write(principal, requirement_id)
        self._ensure_version(requirement, request.expected_version)
        previous = self.requirements.current_version(principal.tenant_id, requirement.id)
        if previous is None:
            raise DomainError("Requirement has no current version")
        new_no = requirement.current_version + 1
        title = request.title or previous.title
        description = request.description if request.description is not None else previous.description
        priority = request.priority if request.priority is not None else previous.priority
        priority_status = (
            request.priority_status.value if request.priority_status is not None else previous.priority_status
        )
        if request.priority is not None and request.priority_status is None:
            # A user editing priority explicitly is confirming it as a user value.
            priority_status = PriorityStatus.USER_CONFIRMED.value
        version = RequirementVersion(
            tenant_id=principal.tenant_id,
            requirement_id=requirement.id,
            version_no=new_no,
            title=title,
            description=description,
            scope_json=previous.scope_json,
            constraint_type=previous.constraint_type,
            priority=priority,
            priority_status=priority_status,
            content_snapshot_json=previous.content_snapshot_json,
            change_type=ChangeType.CORRECTED.value,
            change_reason=request.change_reason or "用户编辑",
            changed_by=principal.user_id,
        )
        self.requirements.add_version(version)
        existing_fields = self.requirements.field_values(
            principal.tenant_id, requirement.id, previous.version_no
        )
        replacement = {f.field_code: f for f in (request.fields or [])}
        for row in existing_fields:
            patch = replacement.pop(row.field_code, None)
            value = patch.normalized_value if patch else row.normalized_value_json
            self.requirements.add_field_value(
                RequirementFieldValue(
                    tenant_id=principal.tenant_id,
                    requirement_id=requirement.id,
                    version_no=new_no,
                    field_code=row.field_code,
                    ordinal=row.ordinal,
                    raw_value_json=row.raw_value_json,
                    normalized_value_json=value,
                    value_type=patch.value_type.value if patch else row.value_type,
                    unit_code=patch.unit_code if patch else row.unit_code,
                    constraint_type=patch.constraint_type.value if patch else row.constraint_type,
                    scope_json=patch.scope if patch else row.scope_json,
                    source_extracted_field_id=row.source_extracted_field_id,
                    field_status=patch.field_status if patch else row.field_status,
                )
            )
        for field_code, patch in replacement.items():
            self.requirements.add_field_value(
                RequirementFieldValue(
                    tenant_id=principal.tenant_id,
                    requirement_id=requirement.id,
                    version_no=new_no,
                    field_code=field_code,
                    ordinal=patch.ordinal,
                    raw_value_json=patch.normalized_value,
                    normalized_value_json=patch.normalized_value,
                    value_type=patch.value_type.value,
                    unit_code=patch.unit_code,
                    constraint_type=patch.constraint_type.value,
                    scope_json=patch.scope,
                    field_status=patch.field_status,
                )
            )
        old_status = RequirementStatus(requirement.status)
        requirement.current_version = new_no
        if old_status is RequirementStatus.CONFIRMED:
            ensure_transition(old_status, RequirementStatus.TO_CONFIRM)
            requirement.status = RequirementStatus.TO_CONFIRM.value
            self.requirements.add_status_history(
                RequirementStatusHistory(
                    tenant_id=principal.tenant_id,
                    requirement_id=requirement.id,
                    version_no=new_no,
                    from_status=old_status.value,
                    to_status=RequirementStatus.TO_CONFIRM.value,
                    reason_code=ReasonCode.SUPERSEDED.value,
                    actor_type=ActorType.USER.value,
                    actor_user_id=principal.user_id,
                )
            )
        self.requirements.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="requirement.updated",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            request_id=request_id,
            source_ip=source_ip,
            before={"version_no": previous.version_no, "title": previous.title},
            after={"version_no": new_no, "title": title, "priority_status": priority_status},
        )
        self.events.emit(
            session,
            "requirement.updated",
            {
                "requirement_id": str(requirement.id),
                "display_no": requirement.display_no,
                "version_no": new_no,
                "changed_fields": sorted(set(replacement) | {f.field_code for f in (request.fields or [])}),
            },
        )
        return requirement

    def confirm(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        request: ConfirmRequirementRequest,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> Requirement:
        requirement, session = self._load_for_write(principal, requirement_id)
        self._ensure_version(requirement, request.expected_version)
        version_no = request.expected_version
        if (
            requirement.status == RequirementStatus.CONFIRMED.value
            and self.requirements.confirmation(principal.tenant_id, requirement.id, version_no) is not None
        ):
            return requirement  # idempotent
        current_status = RequirementStatus(requirement.status)
        if current_status is not RequirementStatus.TO_CONFIRM:
            raise DomainError(
                "Only a TO_CONFIRM requirement can be confirmed",
                details={"code": "INVALID_STATE_TRANSITION", "status": current_status.value},
            )
        ensure_transition(current_status, RequirementStatus.CONFIRMED)
        before_authority = AuthorityStatus(requirement.authority_status)
        self.requirements.add_confirmation(
            RequirementConfirmation(
                tenant_id=principal.tenant_id,
                requirement_id=requirement.id,
                version_no=version_no,
                confirmed_by=principal.user_id,
                confirmation_method=request.confirmation_method.value,
                confirmation_note=request.confirmation_note,
            )
        )
        self.evidence_service.for_confirmation(
            tenant_id=principal.tenant_id,
            requirement_id=requirement.id,
            version_no=version_no,
            confirmed_by=principal.user_id,
            note=request.confirmation_note,
        )
        self.requirements.add_status_history(
            RequirementStatusHistory(
                tenant_id=principal.tenant_id,
                requirement_id=requirement.id,
                version_no=version_no,
                from_status=current_status.value,
                to_status=RequirementStatus.CONFIRMED.value,
                reason_code=ReasonCode.USER_CONFIRMED.value,
                actor_type=ActorType.USER.value,
                actor_user_id=principal.user_id,
            )
        )
        requirement.status = RequirementStatus.CONFIRMED.value
        ensure_authority_status_untouched_by_confirmation(
            before_authority, AuthorityStatus(requirement.authority_status)
        )
        self.requirements.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="requirement.confirmed",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            request_id=request_id,
            source_ip=source_ip,
            before={"status": current_status.value, "authority_status": before_authority.value},
            after={"status": RequirementStatus.CONFIRMED.value, "version_no": version_no},
        )
        self.events.emit(
            session,
            "requirement.confirmed",
            {
                "requirement_id": str(requirement.id),
                "display_no": requirement.display_no,
                "version_no": version_no,
                "confirmed_by": str(principal.user_id),
            },
        )
        return requirement

    def withdraw(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        request: WithdrawRequirementRequest,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> Requirement:
        requirement, session = self._load_for_write(principal, requirement_id)
        self._ensure_version(requirement, request.expected_version)
        current = RequirementStatus(requirement.status)
        ensure_transition(current, RequirementStatus.WITHDRAWN)
        requirement.status = RequirementStatus.WITHDRAWN.value
        requirement.withdrawn_at = datetime.now(UTC)
        self.requirements.add_status_history(
            RequirementStatusHistory(
                tenant_id=principal.tenant_id,
                requirement_id=requirement.id,
                version_no=requirement.current_version,
                from_status=current.value,
                to_status=RequirementStatus.WITHDRAWN.value,
                reason_code=ReasonCode.USER_WITHDREW.value,
                actor_type=ActorType.USER.value,
                actor_user_id=principal.user_id,
            )
        )
        self.requirements.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="requirement.withdrawn",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            request_id=request_id,
            source_ip=source_ip,
            before={"status": current.value},
            after={"status": RequirementStatus.WITHDRAWN.value, "reason": request.reason},
        )
        self.events.emit(
            session,
            "requirement.withdrawn",
            {"requirement_id": str(requirement.id), "display_no": requirement.display_no},
        )
        return requirement

    def revert_rejected_update(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        *,
        expected_version: int,
        previous_version_no: int,
        status_before: RequirementStatus,
        source_message_id: uuid.UUID | None = None,
    ) -> Requirement:
        """Restore the previous values after the user rejects a discrepancy."""
        requirement, session = self._load_for_write(principal, requirement_id)
        self._ensure_version(requirement, expected_version)
        previous = self.requirements.version(principal.tenant_id, requirement.id, previous_version_no)
        previous_values = self.requirements.field_values(
            principal.tenant_id, requirement.id, previous_version_no
        )
        if previous is None or not previous_values:
            raise DomainError("Previous requirement version is unavailable")
        old_status = RequirementStatus(requirement.status)
        if status_before is RequirementStatus.CONFIRMED:
            ensure_transition(old_status, RequirementStatus.CONFIRMED)
        elif status_before is not old_status:
            ensure_transition(old_status, status_before)
        new_no = requirement.current_version + 1
        version = RequirementVersion(
            tenant_id=principal.tenant_id,
            requirement_id=requirement.id,
            version_no=new_no,
            title=previous.title,
            description=previous.description,
            scope_json=previous.scope_json,
            constraint_type=previous.constraint_type,
            priority=previous.priority,
            priority_status=previous.priority_status,
            content_snapshot_json=previous.content_snapshot_json,
            change_type=ChangeType.CORRECTED.value,
            change_reason="用户拒绝最新值，恢复原值",
            source_message_id=source_message_id,
            changed_by=principal.user_id,
        )
        self.requirements.add_version(version)
        for row in previous_values:
            self.requirements.add_field_value(
                RequirementFieldValue(
                    tenant_id=principal.tenant_id,
                    requirement_id=requirement.id,
                    version_no=new_no,
                    field_code=row.field_code,
                    ordinal=row.ordinal,
                    raw_value_json=row.raw_value_json,
                    normalized_value_json=row.normalized_value_json,
                    value_type=row.value_type,
                    unit_code=row.unit_code,
                    constraint_type=row.constraint_type,
                    scope_json=row.scope_json,
                    source_extracted_field_id=row.source_extracted_field_id,
                    field_status=row.field_status,
                )
            )
        if status_before is RequirementStatus.CONFIRMED:
            self.requirements.add_confirmation(
                RequirementConfirmation(
                    tenant_id=principal.tenant_id,
                    requirement_id=requirement.id,
                    version_no=new_no,
                    confirmed_by=principal.user_id,
                    confirmation_method=ConfirmationMethod.EXPLICIT_TEXT.value,
                    confirmation_note="用户拒绝最新值，确认保留原值",
                )
            )
            self.evidence_service.for_confirmation(
                tenant_id=principal.tenant_id,
                requirement_id=requirement.id,
                version_no=new_no,
                confirmed_by=principal.user_id,
                note="用户拒绝最新值，确认保留原值",
            )
        requirement.current_version = new_no
        requirement.status = status_before.value
        self.requirements.add_status_history(
            RequirementStatusHistory(
                tenant_id=principal.tenant_id,
                requirement_id=requirement.id,
                version_no=new_no,
                from_status=old_status.value,
                to_status=status_before.value,
                reason_code=ReasonCode.USER_REJECTED_CHANGE.value,
                actor_type=ActorType.USER.value,
                actor_user_id=principal.user_id,
                source_message_id=source_message_id,
            )
        )
        self.requirements.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="requirement.reverted",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            before={"version_no": expected_version},
            after={"version_no": new_no, "status": status_before.value},
        )
        self.events.emit(
            session,
            "requirement.updated",
            {
                "requirement_id": str(requirement.id),
                "display_no": requirement.display_no,
                "version_no": new_no,
                "reverted": True,
            },
        )
        return requirement

    def status_command(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        request: StatusCommandRequest,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> Requirement:
        ensure_user_command_status(request.target_status)
        requirement, session = self._load_for_write(principal, requirement_id)
        self._ensure_version(requirement, request.expected_version)
        current = RequirementStatus(requirement.status)
        ensure_transition(current, request.target_status)
        requirement.status = request.target_status.value
        reason_map = {
            RequirementStatus.DEFERRED: ReasonCode.USER_DEFERRED,
            RequirementStatus.SKIPPED: ReasonCode.USER_SKIPPED,
            RequirementStatus.NOT_APPLICABLE: ReasonCode.USER_NOT_APPLICABLE,
            RequirementStatus.TO_CLARIFY: ReasonCode.FIELDS_INCOMPLETE,
            RequirementStatus.FOLLOW_UP: ReasonCode.FOLLOW_UP_REQUIRED,
        }
        self.requirements.add_status_history(
            RequirementStatusHistory(
                tenant_id=principal.tenant_id,
                requirement_id=requirement.id,
                version_no=requirement.current_version,
                from_status=current.value,
                to_status=request.target_status.value,
                reason_code=reason_map[request.target_status].value,
                actor_type=ActorType.USER.value,
                actor_user_id=principal.user_id,
            )
        )
        self.requirements.session.flush()
        self.audit.record(
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="requirement.status_changed",
            resource_type="REQUIREMENT",
            resource_id=requirement.id,
            request_id=request_id,
            source_ip=source_ip,
            before={"status": current.value},
            after={"status": request.target_status.value, "reason": request.reason},
        )
        self.events.emit(
            session,
            "requirement.updated",
            {
                "requirement_id": str(requirement.id),
                "display_no": requirement.display_no,
                "version_no": requirement.current_version,
                "changed_fields": ["status"],
            },
        )
        return requirement

    # =====================================================================
    # Authority verification (US2, FR-039/FR-041)
    # =====================================================================
    def add_authority_verification(
        self,
        principal: Principal,
        requirement_id: uuid.UUID,
        request: AuthorityVerificationRequest,
        *,
        request_id: str | None = None,
        source_ip: str | None = None,
    ) -> AuthorityVerification:
        self.authz.ensure_can_verify_authority(principal)
        requirement, session = self._load(principal, requirement_id)
        self.authz.ensure_can_read(principal, session)
        version = self.requirements.version(principal.tenant_id, requirement.id, request.version_no)
        if version is None:
            raise ResourceNotFound("Requirement version not found")
        result = request.verification_result
        verification = AuthorityVerification(
            tenant_id=principal.tenant_id,
            requirement_id=requirement.id,
            version_no=request.version_no,
            verifier_user_id=principal.user_id,
            verifier_role=RoleCode.POLICY_VERIFIER.value,
            source_reference_json=request.source_reference.model_dump(exclude_none=True),
            scope_json=request.scope,
            effective_from=request.effective_from,
            effective_to=request.effective_to,
            verification_result=result,
            note=request.note,
        )
        self.requirements.add_authority_verification(verification)
        if request.version_no == requirement.current_version:
            before = requirement.authority_status
            requirement.authority_status = result
            self.requirements.session.flush()
            self.audit.record(
                tenant_id=principal.tenant_id,
                actor_user_id=principal.user_id,
                action="authority.verified",
                resource_type="REQUIREMENT",
                resource_id=requirement.id,
                request_id=request_id,
                source_ip=source_ip,
                before={"authority_status": before},
                after={
                    "authority_status": result,
                    "verification_id": str(verification.id),
                    "verifier_role": verification.verifier_role,
                },
            )
            self.events.emit(
                session,
                "authority.verified",
                {
                    "requirement_id": str(requirement.id),
                    "verification_id": str(verification.id),
                    "authority_status": result,
                },
            )
        return verification

    # =====================================================================
    # Read models
    # =====================================================================
    def summaries(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID, *, include_withdrawn: bool = True
    ) -> list[RequirementSummaryDto]:
        result: list[RequirementSummaryDto] = []
        for row in self.requirements.list_for_session(
            tenant_id, session_id, include_withdrawn=include_withdrawn
        ):
            version = self.requirements.current_version(tenant_id, row.id)
            if version is None:
                continue
            evidence_rows = self.evidences.list_for_requirement(tenant_id, row.id)
            source_quote, source_message_id = select_source_quote(evidence_rows, version.version_no)
            result.append(
                requirement_summary(
                    row,
                    version_no=version.version_no,
                    title=version.title,
                    constraint_type=version.constraint_type,
                    priority=version.priority,
                    priority_status=version.priority_status,
                    evidence_count=len(evidence_rows),
                    source_quote=source_quote,
                    source_message_id=source_message_id,
                )
            )
        return result

    def stats(self, tenant_id: uuid.UUID, session_id: uuid.UUID) -> RequirementStats:
        stats = RequirementStats()
        for row in self.requirements.list_for_session(tenant_id, session_id):
            stats.total += 1
            stats.by_status[row.status] = stats.by_status.get(row.status, 0) + 1
            stats.by_authority[row.authority_status] = stats.by_authority.get(row.authority_status, 0) + 1
            stats.by_dimension[row.dimension_code] = stats.by_dimension.get(row.dimension_code, 0) + 1
        return stats

    def detail(self, principal: Principal, requirement_id: uuid.UUID) -> RequirementDetailDto:
        requirement, _session = self._load(principal, requirement_id)
        return self._detail(principal.tenant_id, requirement)

    def emergency_detail(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> RequirementDetailDto:
        """Read-only detail for an approved emergency access (T159)."""
        requirement = self.requirements.get(tenant_id, requirement_id)
        if requirement is None:
            raise ResourceNotFound("Requirement not found")
        return self._detail(tenant_id, requirement)

    def _detail(self, tenant_id: uuid.UUID, requirement: Requirement) -> RequirementDetailDto:
        version = self.requirements.current_version(tenant_id, requirement.id)
        if version is None:
            raise ResourceNotFound("Requirement not found")
        versions = self.requirements.versions(tenant_id, requirement.id)
        fields_by_version = {
            v.version_no: self.requirements.field_values(tenant_id, requirement.id, v.version_no)
            for v in versions
        }
        evidence_rows = self.evidences.list_for_requirement(tenant_id, requirement.id)
        source_quote, source_message_id = select_source_quote(evidence_rows, version.version_no)
        conflict_pairs: list[tuple[Conflict, list[ConflictRequirement]]] = []
        if self.conflicts is not None:
            for link in self._conflict_links(tenant_id, requirement.id):
                conflict = self.conflicts.get(tenant_id, link.conflict_id)
                if conflict is not None:
                    conflict_pairs.append((conflict, self.conflicts.links_for(tenant_id, conflict.id)))
        summary = requirement_summary(
            requirement,
            version_no=version.version_no,
            title=version.title,
            constraint_type=version.constraint_type,
            priority=version.priority,
            priority_status=version.priority_status,
            evidence_count=len(evidence_rows),
            open_conflict_count=sum(1 for c, _ in conflict_pairs if c.status == ConflictStatus.OPEN.value),
            source_quote=source_quote,
            source_message_id=source_message_id,
        )
        return requirement_detail(
            summary=summary,
            description=version.description,
            scope=version.scope_json or {},
            withdrawn_at=requirement.withdrawn_at,
            created_at=requirement.created_at,
            fields=fields_by_version.get(version.version_no, []),
            evidences=evidence_rows,
            versions=versions,
            fields_by_version=fields_by_version,
            status_history=self.requirements.status_history(tenant_id, requirement.id),
            confirmations=[
                c
                for c in (
                    self.requirements.confirmation(tenant_id, requirement.id, v.version_no) for v in versions
                )
                if c is not None
            ],
            verifications=self.requirements.authority_verifications(tenant_id, requirement.id),
            conflicts=conflict_pairs,
            follow_ups=self.follow_ups.list_for_requirement(tenant_id, requirement.id),
        )

    def _conflict_links(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> list[ConflictRequirement]:
        if self.conflicts is None:
            return []
        from sqlalchemy import select

        stmt = select(ConflictRequirement).where(
            ConflictRequirement.tenant_id == tenant_id,
            ConflictRequirement.requirement_id == requirement_id,
        )
        return list(self.requirements.session.execute(stmt).scalars())

    def versions(self, principal: Principal, requirement_id: uuid.UUID) -> list[RequirementVersionDto]:
        from roster_agent.application.services.presenters import version_dto

        requirement, _ = self._load(principal, requirement_id)
        versions = self.requirements.versions(principal.tenant_id, requirement.id)
        return [
            version_dto(
                v,
                self.requirements.field_values(principal.tenant_id, requirement.id, v.version_no),
            )
            for v in versions
        ]

    # =====================================================================
    # Helpers used by conflict detection
    # =====================================================================
    def effective_field_rows(
        self, tenant_id: uuid.UUID, session_id: uuid.UUID
    ) -> list[tuple[Requirement, RequirementFieldValue]]:
        return self.requirements.field_values_for_session(tenant_id, session_id)

    @staticmethod
    def _ensure_version(requirement: Requirement, expected: int) -> None:
        if requirement.current_version != expected:
            raise VersionConflict(
                "Requirement version is stale; re-check before applying",
                details={"expected": expected, "actual": requirement.current_version},
            )

    def load_for_worker(self, tenant_id: uuid.UUID, requirement_id: uuid.UUID) -> Requirement | None:
        return self.requirements.get(tenant_id, requirement_id)
