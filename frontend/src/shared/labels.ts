import type {
  AuthorityStatus,
  ImpactLevel,
  PriorityStatus,
  RequirementStatus,
  RequirementType,
  ScenarioType,
  SessionStatus,
} from "./api/types";

export const REQUIREMENT_TYPE_LABELS: Record<RequirementType, string> = {
  PAIN_POINT: "痛点",
  GOAL: "目标",
  FUNCTIONAL: "功能",
  BUSINESS_RULE: "业务规则",
  WORKFLOW: "流程",
  CONSTRAINT: "约束",
  DATA: "数据",
  PERMISSION: "权限",
  INTEGRATION: "集成",
  REPORT: "报表",
  NFR: "非功能",
  ASSUMPTION: "假设",
};

export const STATUS_LABELS: Record<RequirementStatus, string> = {
  RECORDED: "已记录",
  TO_CLARIFY: "待澄清",
  TO_CONFIRM: "待确认",
  CONFIRMED: "已确认",
  FOLLOW_UP: "待跟进",
  CONFLICT: "冲突待处理",
  DEFERRED: "已延后",
  SKIPPED: "已跳过",
  NOT_APPLICABLE: "不适用",
  WITHDRAWN: "已撤回",
};

export const AUTHORITY_LABELS: Record<AuthorityStatus, string> = {
  NOT_REQUIRED: "无需核验",
  TO_VERIFY: "待核验",
  SOURCE_PROVIDED: "已提供依据",
  AUTHORIZED_VERIFIED: "已由授权角色核验",
};

export const PRIORITY_LABELS: Record<PriorityStatus, string> = {
  AI_SUGGESTED: "AI 建议（未确认）",
  USER_CONFIRMED: "用户已确认",
  PROJECT_LEAD_CONFIRMED: "项目负责人已确认",
};

export const SESSION_STATUS_LABELS: Record<SessionStatus, string> = {
  INIT: "初始化",
  COLLECTING: "收集中",
  LISTENING: "静默倾听",
  CLARIFYING: "澄清中",
  REVIEWING: "复盘中",
  REPORT_READY: "报告已生成",
  PAUSED: "已暂停",
  CLOSED: "已结束",
};

export const SCENARIO_LABELS: Record<ScenarioType, string> = {
  NEW_SYSTEM: "新建系统",
  REPLACE_LEGACY: "替换旧系统",
  LOCAL_OPTIMIZATION: "局部优化",
};

export const IMPACT_LABELS: Record<ImpactLevel, { text: string; color: string }> = {
  HIGH: { text: "高影响", color: "red" },
  MEDIUM: { text: "中影响", color: "orange" },
  LOW: { text: "低影响", color: "blue" },
};

export const STATUS_COLORS: Record<RequirementStatus, string> = {
  RECORDED: "default",
  TO_CLARIFY: "orange",
  TO_CONFIRM: "gold",
  CONFIRMED: "green",
  FOLLOW_UP: "purple",
  CONFLICT: "red",
  DEFERRED: "cyan",
  SKIPPED: "default",
  NOT_APPLICABLE: "default",
  WITHDRAWN: "default",
};

export const DIMENSION_LABELS: Record<string, string> = {
  GOAL_SCOPE: "目标与范围",
  ROLES_DECISION: "用户角色与决策关系",
  ORG_UNITS: "组织与排班单元",
  CURRENT_PROCESS_PAIN_POINTS: "现状流程与痛点",
  STAFF_QUALIFICATIONS: "人员与资质",
  SCHEDULE_CYCLE_SHIFTS: "排班周期与班次",
  STAFFING_COVERAGE: "人员配置/覆盖需求",
  HARD_CONSTRAINTS: "硬性约束",
  SOFT_PREFERENCES_FAIRNESS: "软性偏好与公平性",
  AVAILABILITY_LEAVE: "可用性与请休假",
  SCHEDULING_WORKFLOW: "排班工作流",
  EXCEPTIONS_CHANGES: "异常与变更",
  PERMISSIONS_AUDIT_NOTIFICATIONS: "权限、审计与通知",
  DATA_INTEGRATIONS: "数据与系统集成",
  REPORTS_METRICS: "报表与指标",
  NON_FUNCTIONAL_ROLLOUT: "非功能与上线",
  PRIORITY_ACCEPTANCE: "优先级与验收",
};

export function dimensionLabel(code: string): string {
  return DIMENSION_LABELS[code] ?? code;
}

export const INTENT_LABELS: Record<string, string> = {
  ADD_REQUIREMENT: "新增需求",
  MODIFY_REQUIREMENT: "修改需求",
  WITHDRAW_REQUIREMENT: "撤回需求",
  CONFIRM_REQUIREMENT: "确认需求",
  RESOLVE_CONFLICT: "冲突解决",
  DEFER: "延后",
  SKIP: "跳过",
  LISTEN: "静默倾听",
  RESUME: "恢复",
  REPORT: "生成报告",
  CLOSE_SESSION: "结束会话",
  ASK_QUESTION: "提问",
  OFF_TOPIC: "跑题",
  OUT_OF_SCOPE: "范围外",
  SENSITIVE_PRIVACY: "敏感隐私",
};

// Historical analysis rows may still contain these strings; they are not route intents.
export const LEGACY_INTENT_LABELS: Record<string, string> = {
  ANSWER: "回答",
  PRODUCT_HELP: "产品帮助",
  PAUSE_LISTEN: "暂停倾听",
  ASK_CLARIFICATION: "请求澄清",
  REORDER: "重排",
};

export function intentLabel(code: string | null): string {
  if (!code) return "—";
  return INTENT_LABELS[code] ?? LEGACY_INTENT_LABELS[code] ?? code;
}

export const FIELD_STATUS_LABELS: Record<string, string> = {
  RECORDED: "已记录",
  TO_CLARIFY: "待澄清",
  TO_CONFIRM: "待确认",
  CONFIRMED: "已确认",
  FOLLOW_UP: "待跟进",
  CONFLICT: "冲突",
  DEFERRED: "已延后",
  SKIPPED: "已跳过",
  NOT_APPLICABLE: "不适用",
  WITHDRAWN: "已撤回",
};

export const CONFIDENCE_LABELS: Record<string, string> = {
  HIGH: "高",
  MEDIUM: "中",
  LOW: "低",
};

export function fieldStatusLabel(value: string): string {
  return FIELD_STATUS_LABELS[value] ?? value;
}

export function confidenceLabel(value: string): string {
  return CONFIDENCE_LABELS[value] ?? value;
}
