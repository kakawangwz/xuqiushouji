from types import SimpleNamespace

from roster_agent.application.dto.analysis_dto import AnalysisFieldDto
from roster_agent.application.services.field_display import format_field_value
from roster_agent.application.services.presenters import field_dto


def test_prefers_normalized_value_and_appends_unit() -> None:
    assert (
        format_field_value(
            normalized_value=3,
            value_type="INTEGER",
            unit_code="PERSON_PER_SHIFT",
        )
        == "3 PERSON_PER_SHIFT"
    )


def test_falls_back_to_raw_value_then_raw_text() -> None:
    assert (
        format_field_value(
            normalized_value=None,
            raw_value=3,
            value_type="INTEGER",
            unit_code="PERSON_PER_SHIFT",
        )
        == "3 PERSON_PER_SHIFT"
    )
    assert (
        format_field_value(
            normalized_value=None,
            raw_value=None,
            raw_text="至少 3 个护士",
            value_type="INTEGER",
            unit_code="PERSON_PER_SHIFT",
        )
        == "至少 3 个护士"
    )


def test_formats_range_value() -> None:
    assert (
        format_field_value(
            normalized_value={"start": "2026-01-01", "end": "2026-12-31"},
            value_type="RANGE",
        )
        == "2026-01-01 至 2026-12-31"
    )


def test_formats_array_and_object_values() -> None:
    assert (
        format_field_value(normalized_value=["护士", "医生"], value_type="ARRAY")
        == "护士、医生"
    )
    assert (
        format_field_value(
            normalized_value={"org_unit": "普通病区", "shift": "夜班"},
            value_type="OBJECT",
        )
        == "org_unit: 普通病区, shift: 夜班"
    )


def test_formats_boolean_and_clock_values() -> None:
    assert format_field_value(normalized_value=True, value_type="BOOLEAN") == "是"
    assert format_field_value(normalized_value=False, value_type="BOOLEAN") == "否"
    assert (
        format_field_value(normalized_value="20:00", value_type="TIME", unit_code="CLOCK")
        == "20:00"
    )


def test_returns_none_when_all_values_are_empty() -> None:
    assert (
        format_field_value(
            normalized_value=None,
            raw_value=None,
            raw_text=None,
            value_type="STRING",
        )
        is None
    )
    assert (
        format_field_value(
            normalized_value={"start": None, "end": None},
            value_type="RANGE",
        )
        is None
    )


def test_requirement_field_dto_includes_display_value() -> None:
    row = SimpleNamespace(
        field_code="minimum_staff",
        raw_value_json=3,
        normalized_value_json=3,
        value_type="INTEGER",
        unit_code="PERSON_PER_SHIFT",
        scope_json={},
        constraint_type="HARD",
        field_status="RECORDED",
    )
    dto = field_dto(row)
    assert dto.display_value == "3 PERSON_PER_SHIFT"


def test_requirement_field_dto_falls_back_to_raw_value() -> None:
    row = SimpleNamespace(
        field_code="minimum_staff",
        raw_value_json="至少 3 个护士",
        normalized_value_json=None,
        value_type="STRING",
        unit_code=None,
        scope_json={},
        constraint_type="HARD",
        field_status="TO_CONFIRM",
    )
    dto = field_dto(row)
    assert dto.display_value == "至少 3 个护士"


def test_analysis_field_dto_accepts_display_value() -> None:
    dto = AnalysisFieldDto(
        extracted_field_id="field-1",
        dimension_code="STAFFING_COVERAGE",
        dimension_label="人员配置/覆盖需求",
        field_code="minimum_staff",
        label_zh="最低覆盖人数",
        raw_text="至少 3 个护士",
        raw_value=3,
        normalized_value=3,
        display_value="3 PERSON_PER_SHIFT",
        value_type="INTEGER",
        unit_code="PERSON_PER_SHIFT",
        scope={},
        constraint_type="HARD",
        confidence_level="HIGH",
        field_status="RECORDED",
        source_start_utf16=0,
        source_end_utf16=6,
        critical=True,
        ambiguities=[],
    )
    assert dto.display_value == "3 PERSON_PER_SHIFT"
