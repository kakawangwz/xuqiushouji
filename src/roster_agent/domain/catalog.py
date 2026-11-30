"""Field Catalog V1.0.

The catalog is the *only* authority on which ``field_code`` values a proposal may
carry.  ``templates/dictionaries/field_catalog.json`` is a generated mirror; a
unit test asserts both are identical so the JSON can never drift.

Unknown field codes are rejected by the schema validator (constitution IV:
"未定义字段...不得静默忽略").  Keeping the value as ``raw_text`` and raising an
ambiguity is the responsibility of the caller.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from roster_agent.domain.enums import DimensionCode, ValueType
from roster_agent.domain.errors import DomainError

CATALOG_VERSION = "1.0"
DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parents[3] / "templates" / "dictionaries" / "field_catalog.json"
)


@dataclass(frozen=True, slots=True)
class FieldDefinition:
    code: str
    dimension: DimensionCode
    label_zh: str
    value_type: ValueType
    unit_codes: tuple[str, ...] = ()
    critical: bool = False
    allowed_values: tuple[str, ...] = ()


def _f(
    code: str,
    dimension: DimensionCode,
    label_zh: str,
    value_type: ValueType,
    *,
    units: tuple[str, ...] = (),
    critical: bool = False,
    allowed: tuple[str, ...] = (),
) -> FieldDefinition:
    return FieldDefinition(
        code=code,
        dimension=dimension,
        label_zh=label_zh,
        value_type=value_type,
        unit_codes=units,
        critical=critical,
        allowed_values=allowed,
    )


D = DimensionCode

FIELD_DEFINITIONS: tuple[FieldDefinition, ...] = (
    # 1. 目标与范围
    _f("goal_summary", D.GOAL_SCOPE, "目标摘要", ValueType.STRING),
    _f("scope_org_unit", D.GOAL_SCOPE, "适用范围（组织单元）", ValueType.STRING, critical=True),
    _f("effective_period", D.GOAL_SCOPE, "有效期", ValueType.RANGE, critical=True),
    _f("success_criteria", D.GOAL_SCOPE, "成功标准", ValueType.STRING),
    # 2. 用户角色与决策关系
    _f("role_code", D.ROLES_DECISION, "角色代码", ValueType.STRING),
    _f("decision_actor", D.ROLES_DECISION, "决策人", ValueType.STRING),
    _f("approver_role", D.ROLES_DECISION, "审批角色", ValueType.STRING, critical=True),
    _f("escalation_role", D.ROLES_DECISION, "升级处理角色", ValueType.STRING),
    # 3. 组织与排班单元
    _f("org_unit_name", D.ORG_UNITS, "组织单元名称", ValueType.STRING),
    _f("org_unit_type", D.ORG_UNITS, "组织单元类型", ValueType.STRING),
    _f("staffing_unit", D.ORG_UNITS, "排班单元", ValueType.STRING),
    # 4. 现状流程与痛点
    _f("pain_point", D.CURRENT_PROCESS_PAIN_POINTS, "痛点", ValueType.STRING),
    _f("current_process_step", D.CURRENT_PROCESS_PAIN_POINTS, "现状流程步骤", ValueType.STRING),
    # 5. 人员与资质
    _f("position_code", D.STAFF_QUALIFICATIONS, "岗位代码", ValueType.STRING),
    _f("required_qualification", D.STAFF_QUALIFICATIONS, "资质要求", ValueType.STRING, critical=True),
    _f("license_requirement", D.STAFF_QUALIFICATIONS, "执业证书要求", ValueType.STRING),
    # 6. 排班周期与班次
    _f("schedule_cycle", D.SCHEDULE_CYCLE_SHIFTS, "排班周期", ValueType.STRING),
    _f("shift_code", D.SCHEDULE_CYCLE_SHIFTS, "班次代码", ValueType.STRING),
    _f(
        "shift_start_time",
        D.SCHEDULE_CYCLE_SHIFTS,
        "班次开始时间",
        ValueType.TIME,
        units=("CLOCK",),
        critical=True,
    ),
    _f(
        "shift_end_time",
        D.SCHEDULE_CYCLE_SHIFTS,
        "班次结束时间",
        ValueType.TIME,
        units=("CLOCK",),
        critical=True,
    ),
    _f(
        "shift_duration_hours",
        D.SCHEDULE_CYCLE_SHIFTS,
        "班次时长",
        ValueType.DECIMAL,
        units=("HOUR",),
    ),
    _f("night_shift_definition", D.SCHEDULE_CYCLE_SHIFTS, "夜班定义", ValueType.STRING),
    # 7. 人员配置/覆盖需求
    _f(
        "minimum_staff",
        D.STAFFING_COVERAGE,
        "最低覆盖人数",
        ValueType.INTEGER,
        units=("PERSON_PER_SHIFT",),
        critical=True,
    ),
    _f(
        "required_headcount",
        D.STAFFING_COVERAGE,
        "所需人数",
        ValueType.INTEGER,
        units=("PERSON",),
    ),
    _f("staff_to_patient_ratio", D.STAFFING_COVERAGE, "护患比", ValueType.STRING, critical=True),
    # 8. 硬性约束
    _f(
        "max_consecutive_shifts",
        D.HARD_CONSTRAINTS,
        "最大连续班次数",
        ValueType.INTEGER,
        units=("SHIFT",),
    ),
    _f(
        "max_consecutive_nights",
        D.HARD_CONSTRAINTS,
        "最大连续夜班数",
        ValueType.INTEGER,
        units=("SHIFT",),
        critical=True,
    ),
    _f(
        "min_rest_hours",
        D.HARD_CONSTRAINTS,
        "最小休息时长",
        ValueType.DECIMAL,
        units=("HOUR",),
        critical=True,
    ),
    _f(
        "max_monthly_hours",
        D.HARD_CONSTRAINTS,
        "月最大工时",
        ValueType.DECIMAL,
        units=("HOUR",),
    ),
    _f("statutory_rest_rule", D.HARD_CONSTRAINTS, "法定休息规则", ValueType.STRING),
    # 9. 软性偏好与公平性
    _f("fairness_rule", D.SOFT_PREFERENCES_FAIRNESS, "公平性规则", ValueType.STRING),
    _f("night_rotation_rule", D.SOFT_PREFERENCES_FAIRNESS, "夜班轮转规则", ValueType.STRING, critical=True),
    _f(
        "preference_weight",
        D.SOFT_PREFERENCES_FAIRNESS,
        "偏好权重",
        ValueType.DECIMAL,
        units=("PERCENT",),
    ),
    # 10. 可用性与请休假
    _f("leave_request_deadline", D.AVAILABILITY_LEAVE, "请假申请截止", ValueType.DATE),
    _f("availability_window", D.AVAILABILITY_LEAVE, "可用时间窗口", ValueType.RANGE),
    _f("leave_rule", D.AVAILABILITY_LEAVE, "请休假规则", ValueType.STRING),
    # 11. 排班工作流
    _f("schedule_generation_step", D.SCHEDULING_WORKFLOW, "排班生成步骤", ValueType.STRING),
    _f("approval_step", D.SCHEDULING_WORKFLOW, "审批步骤", ValueType.STRING),
    _f("publish_deadline", D.SCHEDULING_WORKFLOW, "发布截止", ValueType.DATE),
    # 12. 异常与变更
    _f("swap_rule", D.EXCEPTIONS_CHANGES, "换班规则", ValueType.STRING),
    _f("urgent_change_rule", D.EXCEPTIONS_CHANGES, "紧急变更规则", ValueType.STRING),
    _f("exception_escalation_rule", D.EXCEPTIONS_CHANGES, "异常升级规则", ValueType.STRING),
    # 13. 权限、审计与通知
    _f("permission_rule", D.PERMISSIONS_AUDIT_NOTIFICATIONS, "权限规则", ValueType.STRING),
    _f("audit_requirement", D.PERMISSIONS_AUDIT_NOTIFICATIONS, "审计要求", ValueType.STRING),
    _f("notification_channel", D.PERMISSIONS_AUDIT_NOTIFICATIONS, "通知渠道", ValueType.STRING),
    # 14. 数据与系统集成
    _f("source_system", D.DATA_INTEGRATIONS, "来源系统", ValueType.STRING),
    _f("integration_direction", D.DATA_INTEGRATIONS, "集成方向", ValueType.STRING),
    _f("data_owner", D.DATA_INTEGRATIONS, "数据责任人", ValueType.STRING),
    # 15. 报表与指标
    _f("report_name", D.REPORTS_METRICS, "报表名称", ValueType.STRING),
    _f("metric_definition", D.REPORTS_METRICS, "指标定义", ValueType.STRING),
    _f("report_frequency", D.REPORTS_METRICS, "报表频率", ValueType.STRING),
    # 16. 非功能与上线
    _f("performance_target", D.NON_FUNCTIONAL_ROLLOUT, "性能目标", ValueType.STRING),
    _f("availability_target", D.NON_FUNCTIONAL_ROLLOUT, "可用性目标", ValueType.STRING),
    _f("rollout_scope", D.NON_FUNCTIONAL_ROLLOUT, "上线范围", ValueType.STRING),
    # 17. 优先级与验收
    _f(
        "priority",
        D.PRIORITY_ACCEPTANCE,
        "优先级",
        ValueType.STRING,
        allowed=("P0", "P1", "P2", "P3"),
    ),
    _f("acceptance_criterion", D.PRIORITY_ACCEPTANCE, "验收标准", ValueType.STRING),
)

#: Critical fields for SC-005.  Any change requires a frozen-eval revision.
CRITICAL_FIELD_CODES: frozenset[str] = frozenset(f.code for f in FIELD_DEFINITIONS if f.critical)


class FieldCatalog:
    """Lookup + validation facade over :data:`FIELD_DEFINITIONS`."""

    def __init__(self, definitions: tuple[FieldDefinition, ...] = FIELD_DEFINITIONS) -> None:
        self._by_code: dict[str, FieldDefinition] = {}
        for definition in definitions:
            if definition.code in self._by_code:
                raise ValueError(f"Duplicate field code {definition.code}")
            self._by_code[definition.code] = definition

    def __contains__(self, code: str) -> bool:
        return code in self._by_code

    def get(self, code: str) -> FieldDefinition:
        try:
            return self._by_code[code]
        except KeyError as exc:
            raise DomainError(
                f"Unknown field_code {code!r}; not in Field Catalog V{CATALOG_VERSION}",
                details={"field_code": code, "catalog_version": CATALOG_VERSION},
            ) from exc

    def by_dimension(self, dimension: DimensionCode) -> tuple[FieldDefinition, ...]:
        return tuple(f for f in FIELD_DEFINITIONS if f.dimension is dimension)

    def is_critical(self, code: str) -> bool:
        return self.get(code).critical

    def validate(
        self,
        *,
        field_code: str,
        dimension: DimensionCode,
        value_type: ValueType,
        unit_code: str | None,
    ) -> FieldDefinition:
        definition = self.get(field_code)
        if definition.dimension is not dimension:
            raise DomainError(
                f"field_code {field_code} belongs to {definition.dimension.value}, not {dimension.value}",
                details={"field_code": field_code, "expected_dimension": definition.dimension.value},
            )
        if definition.value_type is not value_type:
            raise DomainError(
                f"field_code {field_code} expects value_type {definition.value_type.value}",
                details={"field_code": field_code, "expected": definition.value_type.value},
            )
        if unit_code is not None and definition.unit_codes and unit_code not in definition.unit_codes:
            raise DomainError(
                f"unit_code {unit_code} not allowed for {field_code}",
                details={"field_code": field_code, "allowed_units": list(definition.unit_codes)},
            )
        return definition

    def as_json(self) -> dict:
        return {
            "catalog_version": CATALOG_VERSION,
            "fields": [
                {
                    "code": d.code,
                    "dimension": d.dimension.value,
                    "label_zh": d.label_zh,
                    "value_type": d.value_type.value,
                    "unit_codes": list(d.unit_codes),
                    "critical": d.critical,
                    "allowed_values": list(d.allowed_values),
                }
                for d in FIELD_DEFINITIONS
            ],
        }


@lru_cache(maxsize=1)
def get_catalog() -> FieldCatalog:
    return FieldCatalog()


def load_catalog_json(path: Path | None = None) -> dict:
    target = path or DEFAULT_CATALOG_PATH
    with target.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def dump_catalog_json(path: Path | None = None) -> str:
    payload = get_catalog().as_json()
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if path is not None:
        path.write_text(text, encoding="utf-8")
    return text


__all__ = [
    "CATALOG_VERSION",
    "CRITICAL_FIELD_CODES",
    "FieldCatalog",
    "FieldDefinition",
    "dump_catalog_json",
    "get_catalog",
    "load_catalog_json",
]
