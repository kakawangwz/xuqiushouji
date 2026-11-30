"""Field normalisation and field-status assignment (FR-008/FR-010).

Never auto-confirms anything: the strongest status a freshly extracted field can
receive is ``RECORDED``.  Low confidence or stated ambiguity forces
``TO_CLARIFY``; medium confidence forces ``TO_CONFIRM``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from roster_agent.application.dto.analysis_proposal import FieldProposal
from roster_agent.domain.catalog import FieldCatalog, get_catalog
from roster_agent.domain.enums import ConfidenceLevel, FieldStatus, ValueType
from roster_agent.domain.errors import DomainError
from roster_agent.domain.privacy.policies import is_forbidden_employee_field


@dataclass(frozen=True, slots=True)
class NormalizedField:
    dimension: str
    field_code: str
    raw_text: str
    raw_value: Any
    normalized_value: Any
    value_type: ValueType
    unit_code: str | None
    scope: dict[str, Any]
    constraint_type: str
    confidence_level: ConfidenceLevel
    field_status: FieldStatus
    source_start_utf16: int
    source_end_utf16: int
    label_zh: str
    critical: bool
    ambiguities: tuple[str, ...]


class Normalizer:
    def __init__(self, catalog: FieldCatalog | None = None) -> None:
        self.catalog = catalog or get_catalog()

    def normalize(self, proposal: FieldProposal) -> NormalizedField:
        code = proposal.field_code
        if is_forbidden_employee_field(code):
            raise DomainError(
                "Field collects private employee information and is not permitted",
                details={"field_code": code, "code": "EMPLOYEE_PRIVACY_VIOLATION"},
            )
        definition = self.catalog.validate(
            field_code=code,
            dimension=proposal.dimension,
            value_type=proposal.value_type,
            unit_code=proposal.unit_code,
        )
        value = self._normalize_value(proposal.normalized_value, proposal.value_type)
        if definition.allowed_values and value is not None and str(value) not in definition.allowed_values:
            raise DomainError(
                "Value outside the allowed vocabulary",
                details={"field_code": code, "allowed": list(definition.allowed_values)},
            )
        ambiguities = tuple(proposal.ambiguities)
        if proposal.confidence_level is ConfidenceLevel.LOW or ambiguities:
            status = FieldStatus.TO_CLARIFY
        elif proposal.confidence_level is ConfidenceLevel.MEDIUM:
            status = FieldStatus.TO_CONFIRM
        else:
            status = FieldStatus.RECORDED
        return NormalizedField(
            dimension=proposal.dimension.value,
            field_code=code,
            raw_text=proposal.raw_text,
            raw_value=proposal.raw_value,
            normalized_value=value,
            value_type=proposal.value_type,
            unit_code=proposal.unit_code,
            scope=proposal.scope.model_dump(exclude_none=True),
            constraint_type=proposal.constraint_type.value,
            confidence_level=proposal.confidence_level,
            field_status=status,
            source_start_utf16=proposal.source_start_utf16,
            source_end_utf16=proposal.source_end_utf16,
            label_zh=definition.label_zh,
            critical=definition.critical,
            ambiguities=ambiguities,
        )

    @staticmethod
    def _normalize_value(value: Any, value_type: ValueType) -> Any:
        if value is None:
            return None
        if value_type is ValueType.STRING:
            return str(value).strip()
        if value_type is ValueType.INTEGER:
            return int(value)
        if value_type is ValueType.DECIMAL:
            return float(value)
        if value_type is ValueType.BOOLEAN:
            return bool(value)
        if value_type is ValueType.TIME:
            return str(value)
        if value_type is ValueType.DATE:
            return str(value)
        if value_type is ValueType.RANGE:
            if isinstance(value, dict):
                return {"start": value.get("start"), "end": value.get("end")}
            return {"start": None, "end": None}
        if value_type is ValueType.ARRAY:
            return list(value) if isinstance(value, list) else [value]
        if value_type is ValueType.OBJECT:
            return dict(value) if isinstance(value, dict) else {"value": value}
        return value
