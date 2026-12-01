import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AnalysisPanel } from "../AnalysisPanel";

const { getAnalysis } = vi.hoisted(() => ({ getAnalysis: vi.fn() }));

vi.mock("../../../shared/api/client", () => ({
  api: {
    getAnalysis,
    analysisFeedback: vi.fn(),
    correctField: vi.fn(),
  },
  ApiError: class ApiError extends Error {
    code?: string;
  },
}));

const analysis = {
  message_id: "msg-a",
  current: {
    analysis_id: "analysis-1",
    message_id: "msg-a",
    attempt_no: 1,
    analysis_status: "SUCCEEDED",
    schema_version: "1.0",
    primary_intent: "ADD_REQUIREMENT",
    secondary_intents: [],
    operation_types: [],
    related_requirement_display_nos: [],
    dimensions: ["STAFFING_COVERAGE"],
    fields: [
      {
        extracted_field_id: "field-1",
        dimension_code: "STAFFING_COVERAGE",
        dimension_label: "人员配置/覆盖需求",
        field_code: "minimum_staff",
        label_zh: "最低覆盖人数",
        raw_text: "至少 3 个护士",
        raw_value: 3,
        normalized_value: 3,
        display_value: "3 PERSON_PER_SHIFT",
        value_type: "INTEGER",
        unit_code: "PERSON_PER_SHIFT",
        scope: { org_unit_label: "普通病区", shift_label: "夜班" },
        constraint_type: "HARD",
        confidence_level: "HIGH",
        field_status: "RECORDED",
        source_start_utf16: 0,
        source_end_utf16: 6,
        critical: true,
        ambiguities: [],
      },
    ],
    ambiguities: [],
    risk_flags: [],
    next_action: null,
    model_provider: "mock",
    model_name: "mock-roster-model-v1",
    prompt_version: "1.0.0",
    base_session_revision: 1,
    created_at: "2026-01-01T00:00:00Z",
    corrections: [],
  },
  history: [],
};

function renderPanel(props: {
  isPinned?: boolean;
  hasNewer?: boolean;
  onReturnLatest?: () => void;
}) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AnalysisPanel messageId="msg-a" {...props} />
    </QueryClientProvider>,
  );
}

describe("AnalysisPanel history indicators", () => {
  beforeEach(() => {
    getAnalysis.mockReset();
    getAnalysis.mockResolvedValue(analysis);
  });

  afterEach(() => {
    cleanup();
  });

  it("shows the historical indicator and newer-analysis action", async () => {
    const onReturnLatest = vi.fn();
    renderPanel({ isPinned: true, hasNewer: true, onReturnLatest });

    await waitFor(() => expect(getAnalysis).toHaveBeenCalledWith("msg-a"));
    expect(await screen.findByText("正在查看历史解析")).toBeInTheDocument();
    expect(screen.getByText("有新解析，回到最新")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "回到最新" }));
    expect(onReturnLatest).toHaveBeenCalledTimes(1);
  });

  it("shows only the historical indicator when no newer analysis exists", async () => {
    renderPanel({ isPinned: true, hasNewer: false, onReturnLatest: vi.fn() });

    expect(await screen.findByText("正在查看历史解析")).toBeInTheDocument();
    expect(screen.queryByText("有新解析，回到最新")).not.toBeInTheDocument();
  });

  it("shows no history indicator when following latest", async () => {
    renderPanel({ isPinned: false, hasNewer: false });

    await waitFor(() => expect(getAnalysis).toHaveBeenCalled());
    expect(screen.queryByText("正在查看历史解析")).not.toBeInTheDocument();
    expect(screen.queryByText("有新解析，回到最新")).not.toBeInTheDocument();
  });

  it("shows the server display value and formatted scope", async () => {
    renderPanel({ isPinned: false, hasNewer: false });

    expect(await screen.findByText("3 PERSON_PER_SHIFT")).toBeInTheDocument();
    expect(
      screen.getByText("组织单元：普通病区 / 班次：夜班"),
    ).toBeInTheDocument();
  });
});
