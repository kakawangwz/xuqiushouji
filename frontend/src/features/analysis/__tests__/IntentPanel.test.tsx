import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IntentPanel } from "../IntentPanel";

const mocks = vi.hoisted(() => ({
  getAnalysis: vi.fn(),
}));

vi.mock("../../../shared/api/client", () => ({
  api: {
    getAnalysis: mocks.getAnalysis,
  },
}));

const response = {
  message_id: "msg-1",
  current: {
    analysis_id: "analysis-1",
    message_id: "msg-1",
    attempt_no: 1,
    analysis_status: "SUCCEEDED",
    schema_version: "1.0",
    primary_intent: "ADD_REQUIREMENT",
    secondary_intents: ["DEFER"],
    dimensions: ["STAFFING_COVERAGE"],
    fields: [
      {
        extracted_field_id: "field-1",
        dimension_code: "STAFFING_COVERAGE",
        dimension_label: "人员配置/覆盖需求",
        field_code: "minimum_staff",
        label_zh: "最低覆盖人数",
        raw_text: "至少 3 个护士",
        display_value: "3",
        value_type: "NUMBER",
        unit_code: null,
        scope: {},
        constraint_type: "HARD",
        confidence_level: "HIGH",
        field_status: "RECORDED",
        source_start_utf16: 0,
        source_end_utf16: 5,
        critical: true,
      },
    ],
    ambiguities: [
      { dimension_code: "STAFFING_COVERAGE", field_code: "minimum_staff", reason: "单位不明确" },
    ],
    risk_flags: ["NO_REQUIREMENT_CONTENT"],
    model_provider: "mock",
    model_name: "mock-roster-model-v1",
    prompt_version: "v1.3.0",
    created_at: "2026-12-06T01:00:00Z",
  },
  history: [],
};

function renderPanel(
  props: Partial<ComponentProps<typeof IntentPanel>> = {},
) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <IntentPanel messageId="msg-1" {...props} />
    </QueryClientProvider>,
  );
}

describe("IntentPanel", () => {
  beforeEach(() => {
    mocks.getAnalysis.mockReset();
    mocks.getAnalysis.mockResolvedValue(response);
  });

  afterEach(() => {
    cleanup();
  });

  it("shows intents, dimensions and read-only fields", async () => {
    renderPanel();

    await waitFor(() => expect(screen.getByText("本轮意图理解")).toBeInTheDocument());
    expect(screen.getByText("新增需求")).toBeInTheDocument();
    expect(screen.getByText("延后")).toBeInTheDocument();
    expect(screen.getAllByText("人员配置/覆盖需求").length).toBeGreaterThan(0);
    expect(screen.getByText("最低覆盖人数")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("高")).toBeInTheDocument();
    expect(screen.getByText("已记录")).toBeInTheDocument();
    expect(screen.getByText("存在歧义，相关字段不会被自动确认")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "纠正" })).toBeNull();
    expect(screen.queryByRole("button", { name: "标记正确" })).toBeNull();
  });

  it("offers a return-to-latest action while pinned", async () => {
    const onReturnLatest = vi.fn();
    renderPanel({ isPinned: true, hasNewer: true, onReturnLatest });

    await waitFor(() => expect(screen.getByText("有新解析，正在查看历史解析")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "回到最新" }));

    expect(onReturnLatest).toHaveBeenCalled();
  });

  it("shows pending state without substituting another message", async () => {
    mocks.getAnalysis.mockResolvedValue({ message_id: "msg-1", current: null, history: [] });
    renderPanel({ processingStatus: "PROCESSING" });

    await waitFor(() =>
      expect(screen.getByText("该消息正在解析/排队中，请稍候")).toBeInTheDocument(),
    );
  });
});
