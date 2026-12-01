// Mirrors the backend DTOs (src/roster_agent/application/dto/api_models.py).
// Field names are intentionally snake_case to match the REST contract verbatim.

export type RequirementType =
  | "PAIN_POINT" | "GOAL" | "FUNCTIONAL" | "BUSINESS_RULE" | "WORKFLOW" | "CONSTRAINT"
  | "DATA" | "PERMISSION" | "INTEGRATION" | "REPORT" | "NFR" | "ASSUMPTION";

export type RequirementStatus =
  | "RECORDED" | "TO_CLARIFY" | "TO_CONFIRM" | "CONFIRMED" | "FOLLOW_UP"
  | "CONFLICT" | "DEFERRED" | "SKIPPED" | "NOT_APPLICABLE" | "WITHDRAWN";

export type AuthorityStatus = "NOT_REQUIRED" | "TO_VERIFY" | "SOURCE_PROVIDED" | "AUTHORIZED_VERIFIED";
export type PriorityStatus = "AI_SUGGESTED" | "USER_CONFIRMED" | "PROJECT_LEAD_CONFIRMED";
export type ConstraintType = "HARD" | "SOFT" | "UNDETERMINED";
export type SessionStatus =
  | "INIT" | "COLLECTING" | "LISTENING" | "CLARIFYING" | "REVIEWING"
  | "REPORT_READY" | "PAUSED" | "CLOSED";
export type ScenarioType = "NEW_SYSTEM" | "REPLACE_LEGACY" | "LOCAL_OPTIMIZATION";
export type QuestionNodeStatus =
  | "NOT_STARTED" | "READY" | "ASKED" | "ENOUGH_INFO" | "DEFERRED"
  | "SKIPPED" | "NOT_APPLICABLE" | "BLOCKED";
export type ConflictStatus = "OPEN" | "RESOLVED";
export type ImpactLevel = "HIGH" | "MEDIUM" | "LOW";
export type ReportType = "STAGE" | "FINAL" | "CHANGE";
export type FollowUpStatus = "OPEN" | "RESOLVED" | "CANCELLED";

export interface ApiErrorBody {
  code: string;
  message: string;
  request_id?: string | null;
  details?: Record<string, unknown>;
}

export interface MeResponse {
  user_id: string;
  tenant_id: string;
  display_name: string;
  roles: string[];
  scopes: { scope_type: string; scope_code: string }[];
}

export interface SessionSummary {
  session_id: string;
  title: string;
  status: SessionStatus;
  scenario_type: ScenarioType;
  template_code: string;
  template_version: string;
  revision: number;
  question_plan_revision: number;
  created_at: string;
  updated_at: string;
  closed_at: string | null;
  latest_report_version: number | null;
}

export interface SessionDetail extends SessionSummary {
  created_by: string;
  declared_business_role: string | null;
  scope: Record<string, unknown>;
  next_input_seq: number;
  next_process_input_seq: number;
  processing_blocked_message_id: string | null;
  processing_block_reason: string | null;
}

export interface SessionCreated {
  session_id: string;
  status: SessionStatus;
  template_code: string;
  template_version: string;
  scenario_type: ScenarioType;
  revision: number;
  created_at: string;
}

export interface MessageDto {
  message_id: string;
  session_id: string;
  sender_type: "USER" | "ASSISTANT" | "SYSTEM";
  input_seq: number | null;
  message_order: number;
  content_redacted: string;
  content_status: "SAFE" | "REDACTED";
  processing_status: string;
  error_code: string | null;
  accepted_at: string;
  processed_at: string | null;
}

export interface MessageAccepted {
  message_id: string;
  session_id: string;
  input_seq: number;
  processing_status: string;
  accepted_at: string;
  events_url: string;
}

export interface RequirementSummary {
  requirement_id: string;
  display_no: string;
  title: string;
  requirement_type: RequirementType;
  status: RequirementStatus;
  authority_status: AuthorityStatus;
  dimension_code: string;
  constraint_type: ConstraintType;
  priority: string | null;
  priority_status: PriorityStatus | null;
  version_no: number;
  updated_at: string;
  evidence_count: number;
  open_conflict_count: number;
  source_quote: string | null;
  source_message_id: string | null;
}

export interface RequirementField {
  field_code: string;
  label_zh: string | null;
  raw_value: unknown;
  normalized_value: unknown;
  display_value: string | null;
  value_type: string;
  unit_code: string | null;
  scope: Record<string, unknown>;
  constraint_type: ConstraintType;
  field_status: string;
  critical: boolean;
}

export interface EvidenceDto {
  evidence_id: string;
  evidence_type: string;
  source_message_id: string | null;
  source_start_utf16: number | null;
  source_end_utf16: number | null;
  quote_redacted: string | null;
  actor_user_id: string | null;
  created_at: string | null;
}

export interface RequirementVersionDto {
  version_no: number;
  title: string;
  description: string;
  scope: Record<string, unknown>;
  constraint_type: ConstraintType;
  priority: string | null;
  priority_status: PriorityStatus;
  change_type: string;
  change_reason: string | null;
  source_message_id: string | null;
  changed_by: string | null;
  created_at: string | null;
  fields: RequirementField[];
}

export interface RequirementDetail extends RequirementSummary {
  description: string;
  scope: Record<string, unknown>;
  withdrawn_at: string | null;
  created_at: string | null;
  fields: RequirementField[];
  evidences: EvidenceDto[];
  versions: RequirementVersionDto[];
  status_history: Record<string, unknown>[];
  confirmations: Record<string, unknown>[];
  authority_verifications: Record<string, unknown>[];
  conflicts: Record<string, unknown>[];
  follow_ups: Record<string, unknown>[];
}

export interface RequirementStats {
  total: number;
  by_status: Record<string, number>;
  by_authority: Record<string, number>;
  by_dimension: Record<string, number>;
}

export interface RequirementListResponse {
  items: RequirementSummary[];
  stats: RequirementStats;
  next_cursor: string | null;
}

export interface AnalysisField {
  extracted_field_id: string;
  dimension_code: string;
  dimension_label: string;
  field_code: string;
  label_zh: string | null;
  raw_text: string;
  raw_value: unknown;
  normalized_value: unknown;
  display_value: string | null;
  value_type: string;
  unit_code: string | null;
  scope: Record<string, unknown>;
  constraint_type: string;
  confidence_level: string;
  field_status: string;
  source_start_utf16: number;
  source_end_utf16: number;
  critical: boolean;
  ambiguities: string[];
}

export interface AnalysisAttempt {
  analysis_id: string;
  message_id: string;
  attempt_no: number;
  analysis_status: string;
  primary_intent: string | null;
  secondary_intents: string[];
  operation_types: string[];
  related_requirement_display_nos: string[];
  dimensions: string[];
  fields: AnalysisField[];
  ambiguities: { dimension_code: string; field_code: string; reason: string }[];
  risk_flags: string[];
  next_action: string | null;
  model_provider: string;
  model_name: string;
  prompt_version: string;
  base_session_revision: number;
  created_at: string;
  corrections: { correction_id: string; extracted_field_id: string; old_value: unknown; new_value: unknown; reason: string | null; created_at: string }[];
}

export interface AnalysisResponse {
  message_id: string;
  current: AnalysisAttempt | null;
  history: AnalysisAttempt[];
}

export interface QuestionMissingField {
  field_code: string;
  label_zh: string;
}

export interface QuestionNode {
  question_id: string;
  dimension_code: string;
  dimension_label: string;
  status: QuestionNodeStatus;
  priority: number;
  position: number;
  coverage: Record<string, unknown>;
  missing_fields: QuestionMissingField[];
  partial: boolean;
  follow_up_asks: number;
}

export interface QuestionPlan {
  plan_revision: number;
  nodes: QuestionNode[];
  next_question_id: string | null;
  next_question_text: string | null;
}

export interface ConflictParticipant {
  requirement_id: string;
  display_no: string;
  version_no: number;
  title: string;
  status_before_conflict: RequirementStatus;
  evidence_id: string | null;
}

export interface ConflictDto {
  conflict_id: string;
  session_id: string;
  conflict_type: string;
  rule_code: string | null;
  impact_level: ImpactLevel;
  detector_type: string;
  status: ConflictStatus;
  description: string;
  resolution_question: string | null;
  resolution_summary: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
  participants: ConflictParticipant[];
}

export interface FollowUpDto {
  follow_up_id: string;
  requirement_id: string;
  requirement_display_no: string | null;
  follow_up_type: string;
  todo: string;
  responsible_role: string | null;
  owner_user_id: string | null;
  due_date: string | null;
  dependency_material: string | null;
  status: FollowUpStatus;
  created_at: string;
  updated_at: string;
}

export interface ReportSummary {
  report_id: string;
  session_id: string;
  report_type: ReportType;
  report_version: number;
  snapshot_revision: number;
  snapshot_hash: string;
  content_hash: string;
  status: string;
  generated_by: string;
  generated_at: string;
  unresolved_total: number;
  collection_complete: boolean;
}

export interface ReportDetail extends ReportSummary {
  snapshot: Record<string, unknown>;
}

export interface ReportMarkdown {
  report_id: string;
  report_version: number;
  content_md: string;
  content_hash: string;
}

export interface ReportRequestResponse {
  report_request_id: string;
  session_id: string;
  report_type: ReportType;
  status: string;
  requested_after_input_seq: number;
  created_at: string;
}

export interface DeletionRequestDto {
  request_id: string;
  resource_type: "MESSAGE_CONTENT" | "REPORT_CONTENT" | "SESSION_CONTENT";
  status: "PENDING_APPROVAL" | "APPROVED" | "REJECTED" | "EXECUTING" | "SUCCEEDED" | "FAILED";
  requested_by: string;
  reason: string;
  legal_basis: string;
  retention_policy_version: string;
  approval_note: string | null;
  approved_by: string | null;
  approved_at: string | null;
  rejection_reason: string | null;
  rejected_by: string | null;
  executed_by: string | null;
  executed_at: string | null;
  result: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface SessionRestore {
  session: SessionDetail;
  messages: MessageDto[];
  requirements: RequirementSummary[];
  question_plan: QuestionPlan;
  latest_report: ReportSummary | null;
  consistency: {
    message_order_contiguous: boolean;
    unprocessed_input_count: number;
    failed_final_count: number;
    open_clarification_count: number;
    session_revision: number;
    question_plan_revision: number;
    latest_report_version: number | null;
    consistent: boolean;
  };
}

export interface TemplateSummary {
  template_code: string;
  version: string;
  published_at: string | null;
  dimensions: string[];
}

export interface SseEvent {
  id: number;
  event: string;
  data: Record<string, unknown>;
}
