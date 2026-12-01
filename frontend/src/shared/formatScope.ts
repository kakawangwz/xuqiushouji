const SCOPE_LABELS: Record<string, string> = {
  org_unit_label: "组织单元",
  department_label: "科室",
  campus_label: "院区",
  shift_label: "班次",
  position_label: "岗位",
  role_label: "角色",
  person_type_label: "人员类型",
};

export function formatScope(scope: Record<string, unknown>): string {
  const parts = Object.entries(SCOPE_LABELS).flatMap(([key, label]) => {
    const value = scope[key];
    if (value === undefined || value === null || value === "") return [];
    return [`${label}：${String(value)}`];
  });
  return parts.length ? parts.join(" / ") : "未指定";
}
