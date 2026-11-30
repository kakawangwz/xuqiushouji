import { Radio, Space, Typography } from "antd";
import type { ScenarioType } from "../../shared/api/types";
import { SCENARIO_LABELS } from "../../shared/labels";

const DESCRIPTIONS: Record<ScenarioType, string> = {
  NEW_SYSTEM: "从零梳理排班需求，覆盖 17 个维度。",
  REPLACE_LEGACY: "替换现有排班系统，重点核对差异与迁移约束。",
  LOCAL_OPTIMIZATION: "只针对局部问题（如夜班公平）收窄提问范围。",
};

export function ScenarioSelector({
  value,
  onChange,
}: {
  value: ScenarioType;
  onChange: (value: ScenarioType) => void;
}) {
  return (
    <Radio.Group
      value={value}
      onChange={(event) => onChange(event.target.value as ScenarioType)}
      style={{ width: "100%" }}
    >
      <Space direction="vertical" style={{ width: "100%" }}>
        {(Object.keys(DESCRIPTIONS) as ScenarioType[]).map((scenario) => (
          <Radio key={scenario} value={scenario} style={{ alignItems: "flex-start" }}>
            <strong>{SCENARIO_LABELS[scenario]}</strong>
            <Typography.Paragraph type="secondary" style={{ margin: 0, fontSize: 12 }}>
              {DESCRIPTIONS[scenario]}
            </Typography.Paragraph>
          </Radio>
        ))}
      </Space>
    </Radio.Group>
  );
}
