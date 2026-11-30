// Typed REST client. The backend snapshot is the only source of truth: nothing
// here infers business state.

import type {
  AnalysisResponse,
  ConflictDto,
  DeletionRequestDto,
  FollowUpDto,
  MeResponse,
  MessageAccepted,
  MessageDto,
  QuestionPlan,
  ReportDetail,
  ReportMarkdown,
  ReportRequestResponse,
  ReportSummary,
  RequirementDetail,
  RequirementListResponse,
  RequirementVersionDto,
  SessionCreated,
  SessionDetail,
  SessionRestore,
  SessionSummary,
  TemplateSummary,
} from "./types";
import type { ApiErrorBody } from "./types";

const TOKEN_KEY = "roster_token";

export const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export function getToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: Record<string, unknown>;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.requestId = body.request_id ?? null;
    this.details = body.details ?? {};
  }
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
  raw?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;

  const response = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? "GET",
    headers,
    credentials: "include",
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  const payload: unknown = text ? JSON.parse(text) : {};
  if (!response.ok) {
    const body = payload as ApiErrorBody;
    throw new ApiError(response.status, {
      code: body.code ?? "UNKNOWN_ERROR",
      message: body.message ?? `请求失败 (${response.status})`,
      request_id: body.request_id ?? null,
      details: body.details ?? {},
    });
  }
  return payload as T;
}

type QueryValue = string | number | boolean | undefined | null | string[];

function query(params: Record<string, QueryValue>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      if (!value.length) continue;
      for (const item of value) search.append(key, item);
      continue;
    }
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  login: (subject: string, password: string) =>
    request<{ access_token: string; expires_in: number }>("/auth/login", {
      method: "POST",
      body: { issuer: "local", subject, password },
    }),
  me: () => request<MeResponse>("/auth/me"),
  templates: () => request<TemplateSummary[]>("/templates"),

  listSessions: (cursor?: string, limit = 20) =>
    request<{ items: SessionSummary[]; next_cursor: string | null }>(
      `/sessions${query({ cursor, limit })}`,
    ),
  createSession: (body: {
    title: string;
    scenario_type: string;
    template_code?: string;
    declared_business_role?: string | null;
    scope?: Record<string, unknown>;
  }) =>
    request<SessionCreated>("/sessions", {
      method: "POST",
      body,
      idempotencyKey: newIdempotencyKey(),
    }),
  getSession: (sessionId: string) => request<SessionDetail>(`/sessions/${sessionId}`),
  patchSession: (sessionId: string, body: { title?: string; expected_revision?: number }) =>
    request<SessionDetail>(`/sessions/${sessionId}`, { method: "PATCH", body }),
  controlSession: (
    sessionId: string,
    body: { command: string; expected_session_revision?: number; reason?: string },
  ) => request<SessionDetail>(`/sessions/${sessionId}/controls`, { method: "POST", body }),
  restoreSession: (sessionId: string) => request<SessionRestore>(`/sessions/${sessionId}/restore`),

  listMessages: (sessionId: string, cursor?: string, limit = 50) =>
    request<{ items: MessageDto[]; next_cursor: string | null }>(
      `/sessions/${sessionId}/messages${query({ cursor, limit })}`,
    ),
  sendMessage: (sessionId: string, content: string) =>
    request<MessageAccepted>(`/sessions/${sessionId}/messages`, {
      method: "POST",
      body: { content },
      idempotencyKey: newIdempotencyKey(),
    }),
  getMessage: (messageId: string) => request<MessageDto>(`/messages/${messageId}`),
  retryMessage: (messageId: string) =>
    request<MessageDto>(`/messages/${messageId}/retry`, { method: "POST" }),
  skipProcessing: (messageId: string) =>
    request<MessageDto>(`/messages/${messageId}/skip-processing`, { method: "POST" }),

  getAnalysis: (messageId: string) => request<AnalysisResponse>(`/messages/${messageId}/analysis`),
  correctField: (
    analysisId: string,
    body: {
      extracted_field_id: string;
      new_value: unknown;
      new_unit_code?: string | null;
      new_scope?: Record<string, unknown>;
      reason?: string;
      apply_to_requirement_id?: string;
      expected_requirement_version?: number;
    },
  ) =>
    request<{ correction_id: string; applied_requirement_id: string | null; applied_version_no: number | null }>(
      `/analyses/${analysisId}/corrections`,
      { method: "POST", body },
    ),
  analysisFeedback: (analysisId: string, feedbackType: string, comment?: string) =>
    request<Record<string, unknown>>(`/analyses/${analysisId}/feedback`, {
      method: "POST",
      body: { feedback_type: feedbackType, comment },
    }),

  listRequirements: (
    sessionId: string,
    filters: Record<string, string | boolean | string[] | undefined>,
    cursor?: string,
    limit = 50,
  ) =>
    request<RequirementListResponse>(
      `/sessions/${sessionId}/requirements${query({ ...filters, cursor, limit })}`,
    ),
  getRequirement: (requirementId: string) =>
    request<RequirementDetail>(`/requirements/${requirementId}`),
  patchRequirement: (
    requirementId: string,
    body: Record<string, unknown>,
  ) => request<RequirementDetail>(`/requirements/${requirementId}`, { method: "PATCH", body }),
  confirmRequirement: (requirementId: string, expectedVersion: number, note?: string) =>
    request<RequirementDetail>(`/requirements/${requirementId}/confirm`, {
      method: "POST",
      body: {
        expected_version: expectedVersion,
        confirmation_method: "WEB_BUTTON",
        confirmation_note: note,
      },
    }),
  withdrawRequirement: (requirementId: string, expectedVersion: number, reason: string) =>
    request<RequirementDetail>(`/requirements/${requirementId}/withdraw`, {
      method: "POST",
      body: { expected_version: expectedVersion, reason },
    }),
  statusCommand: (
    requirementId: string,
    expectedVersion: number,
    targetStatus: string,
    reason: string,
  ) =>
    request<RequirementDetail>(`/requirements/${requirementId}/status`, {
      method: "POST",
      body: { expected_version: expectedVersion, target_status: targetStatus, reason },
    }),
  verifyAuthority: (
    requirementId: string,
    body: {
      version_no: number;
      source_reference: { title: string; document_no: string; version: string; clause?: string; url?: string };
      scope?: Record<string, unknown>;
      effective_from?: string | null;
      effective_to?: string | null;
      verification_result: "SOURCE_PROVIDED" | "AUTHORIZED_VERIFIED";
      note?: string;
    },
  ) =>
    request<Record<string, unknown>>(`/requirements/${requirementId}/authority-verifications`, {
      method: "POST",
      body,
    }),
  listVersions: (requirementId: string) =>
    request<RequirementVersionDto[]>(`/requirements/${requirementId}/versions`),

  getQuestionPlan: (sessionId: string) =>
    request<QuestionPlan>(`/sessions/${sessionId}/question-plan`),
  patchQuestionPlan: (
    sessionId: string,
    body: {
      expected_question_plan_revision: number;
      action: string;
      question_ids: string[];
      reason: string;
    },
  ) =>
    request<QuestionPlan>(`/sessions/${sessionId}/question-plan`, { method: "PATCH", body }),

  listConflicts: (sessionId: string, status?: string) =>
    request<{ items: ConflictDto[] }>(`/sessions/${sessionId}/conflicts${query({ status })}`),
  resolveConflict: (
    conflictId: string,
    body: { resolution_summary: string; resulting_requirement_ids: string[]; expected_versions: Record<string, number> },
  ) => request<ConflictDto>(`/conflicts/${conflictId}/resolve`, { method: "POST", body }),

  listFollowUps: (sessionId: string, status?: string) =>
    request<{ items: FollowUpDto[] }>(`/sessions/${sessionId}/follow-ups${query({ status })}`),
  updateFollowUp: (followUpId: string, body: Record<string, unknown>) =>
    request<FollowUpDto>(`/follow-ups/${followUpId}`, { method: "PATCH", body }),

  requestReport: (
    sessionId: string,
    body: { report_type: string; requested_after_input_seq?: number | null },
  ) =>
    request<ReportRequestResponse>(`/sessions/${sessionId}/reports`, {
      method: "POST",
      body,
      idempotencyKey: newIdempotencyKey(),
    }),
  getReportRequest: (requestId: string) =>
    request<ReportRequestResponse>(`/report-requests/${requestId}`),
  listReports: (sessionId: string) => request<ReportSummary[]>(`/sessions/${sessionId}/reports`),
  getReport: (reportId: string) => request<ReportDetail>(`/reports/${reportId}`),
  getReportMarkdown: (reportId: string) =>
    request<ReportMarkdown>(`/reports/${reportId}/markdown`),

  createDeletion: (body: {
    resource_type: string;
    resource_ids: string[];
    reason: string;
    legal_basis: string;
    retention_policy_version: string;
  }) =>
    request<DeletionRequestDto>("/admin/deletions", {
      method: "POST",
      body,
      idempotencyKey: newIdempotencyKey(),
    }),
  getDeletion: (requestId: string) => request<DeletionRequestDto>(`/admin/deletions/${requestId}`),
  approveDeletion: (requestId: string, note: string) =>
    request<DeletionRequestDto>(`/admin/deletions/${requestId}/approve`, {
      method: "POST",
      body: { expected_status: "PENDING_APPROVAL", approval_note: note },
      idempotencyKey: newIdempotencyKey(),
    }),
  rejectDeletion: (requestId: string, reason: string) =>
    request<DeletionRequestDto>(`/admin/deletions/${requestId}/reject`, {
      method: "POST",
      body: { expected_status: "PENDING_APPROVAL", rejection_reason: reason },
      idempotencyKey: newIdempotencyKey(),
    }),
  executeDeletion: (requestId: string) =>
    request<DeletionRequestDto>(`/admin/deletions/${requestId}/execute`, {
      method: "POST",
      body: { expected_status: "APPROVED", confirmation: "EXECUTE" },
      idempotencyKey: newIdempotencyKey(),
    }),
};
