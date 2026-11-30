import { Tag, Tooltip } from "antd";
import {
  AUTHORITY_LABELS,
  PRIORITY_LABELS,
  REQUIREMENT_TYPE_LABELS,
  STATUS_COLORS,
  STATUS_LABELS,
} from "../labels";
import type { AuthorityStatus, PriorityStatus, RequirementStatus, RequirementType } from "../api/types";

// The three requirement attributes are ALWAYS rendered separately. They must
// never be collapsed into one badge (constitution II).

export function TypeBadge({ type }: { type: RequirementType }) {
  return <Tag color="blue">{REQUIREMENT_TYPE_LABELS[type]}</Tag>;
}

export function StatusBadge({ status }: { status: RequirementStatus }) {
  return <Tag color={STATUS_COLORS[status]}>{STATUS_LABELS[status]}</Tag>;
}

export function AuthorityStatusBadge({ status }: { status: AuthorityStatus }) {
  const color = status === "AUTHORIZED_VERIFIED" ? "green" : status === "TO_VERIFY" ? "volcano" : "default";
  return (
    <Tag color={color} aria-label={`制度核验状态：${AUTHORITY_LABELS[status]}`}>
      {AUTHORITY_LABELS[status]}
    </Tag>
  );
}

export function PriorityBadge({
  priority,
  priorityStatus,
}: {
  priority: string | null;
  priorityStatus: PriorityStatus | null;
}) {
  if (!priority) return null;
  const suggested = priorityStatus === "AI_SUGGESTED";
  return (
    <Tooltip title={priorityStatus ? PRIORITY_LABELS[priorityStatus] : "未标注来源"}>
      <Tag color={suggested ? "processing" : "geekblue"}>
        {priority}
        {suggested ? "（AI 建议，未确认）" : ""}
      </Tag>
    </Tooltip>
  );
}
