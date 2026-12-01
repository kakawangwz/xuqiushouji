from types import SimpleNamespace

from roster_agent.application.services.requirement_service import RequirementService
from roster_agent.domain.catalog import get_catalog
from roster_agent.domain.enums import DimensionCode


def _service() -> RequirementService:
    service = RequirementService.__new__(RequirementService)
    service.catalog = get_catalog()
    return service


def test_title_formats_range_without_object_repr() -> None:
    field = SimpleNamespace(
        field_code="effective_period",
        normalized_value_json={"start": "2026-01-01", "end": "2026-12-31"},
        raw_value_json=None,
        raw_text="2026 年全年",
        value_type="RANGE",
        unit_code=None,
        field_status="RECORDED",
        scope_json={},
    )

    title = _service()._title(DimensionCode.GOAL_SCOPE, [field])

    assert "2026-01-01 至 2026-12-31" in title
    assert "[object Object]" not in title


def test_title_uses_display_value_and_scope_prefix() -> None:
    field = SimpleNamespace(
        field_code="minimum_staff",
        normalized_value_json=3,
        raw_value_json=3,
        raw_text="至少 3 个护士",
        value_type="INTEGER",
        unit_code="PERSON_PER_SHIFT",
        field_status="RECORDED",
        scope_json={"org_unit_label": "普通病区", "shift_label": "夜班"},
    )

    title = _service()._title(DimensionCode.STAFFING_COVERAGE, [field])

    assert title == "普通病区 夜班 最低覆盖人数：3 PERSON_PER_SHIFT"


def test_description_falls_back_to_raw_text() -> None:
    field = SimpleNamespace(
        field_code="minimum_staff",
        normalized_value_json=None,
        raw_value_json=None,
        raw_text="至少 3 个护士",
        value_type="STRING",
        unit_code=None,
        field_status="TO_CONFIRM",
    )

    assert RequirementService._description([field]) == "minimum_staff: 至少 3 个护士"


def test_description_formats_range() -> None:
    field = SimpleNamespace(
        field_code="effective_period",
        normalized_value_json={"start": "2026-01-01", "end": "2026-12-31"},
        raw_value_json=None,
        raw_text="2026 年全年",
        value_type="RANGE",
        unit_code=None,
        field_status="RECORDED",
    )

    assert (
        RequirementService._description([field])
        == "effective_period: 2026-01-01 至 2026-12-31"
    )
