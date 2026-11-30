"""Field Catalog is frozen and the generated JSON mirror cannot drift."""

from __future__ import annotations

import pytest

from roster_agent.domain.catalog import (
    CRITICAL_FIELD_CODES,
    FIELD_DEFINITIONS,
    get_catalog,
    load_catalog_json,
)
from roster_agent.domain.enums import DimensionCode, ValueType
from roster_agent.domain.errors import DomainError


def test_json_mirror_matches_python_definitions() -> None:
    assert load_catalog_json() == get_catalog().as_json()


def test_all_17_dimensions_are_covered() -> None:
    covered = {definition.dimension for definition in FIELD_DEFINITIONS}
    assert covered == set(DimensionCode)


def test_sc005_critical_fields_are_present() -> None:
    assert {
        "shift_start_time",
        "shift_end_time",
        "minimum_staff",
        "required_qualification",
        "max_consecutive_nights",
        "min_rest_hours",
        "approver_role",
        "scope_org_unit",
        "effective_period",
    } <= CRITICAL_FIELD_CODES


def test_unknown_field_code_is_rejected() -> None:
    with pytest.raises(DomainError):
        get_catalog().get("diagnosis")


def test_field_type_and_unit_are_validated() -> None:
    catalog = get_catalog()
    catalog.validate(
        field_code="minimum_staff",
        dimension=DimensionCode.STAFFING_COVERAGE,
        value_type=ValueType.INTEGER,
        unit_code="PERSON_PER_SHIFT",
    )
    with pytest.raises(DomainError):
        catalog.validate(
            field_code="minimum_staff",
            dimension=DimensionCode.STAFFING_COVERAGE,
            value_type=ValueType.STRING,
            unit_code=None,
        )
