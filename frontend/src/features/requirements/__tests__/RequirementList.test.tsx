import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RequirementList } from "../RequirementList";
import type { RequirementSummary } from "../../../shared/api/types";

const { listRequirements } = vi.hoisted(() => ({ listRequirements: vi.fn() }));

vi.mock("../../../shared/api/client", () => ({
  api: { listRequirements },
}));

const baseItem: RequirementSummary = {
  requirement_id: "req-1",
  display_no: "REQ-001",
  title: "普通病区 夜班 最低覆盖人数：3",
  requirement_type: "BUSINESS_RULE",
  status: "TO_CONFIRM",
  authority_status: "TO_VERIFY",
  dimension_code: "STAFFING_COVERAGE",
  constraint_type: "HARD",
  priority: null,
  priority_status: null,
  version_no: 1,
  updated_at: "2026-12-01T00:00:00Z",
  evidence_count: 1,
  open_conflict_count: 0,
  source_quote: "夜班至少 3 个护士",
  source_message_id: "msg-1",
};

function renderList(
  items: RequirementSummary[],
  callbacks: {
    onSelect?: (requirement: RequirementSummary) => void;
    onLocateSource?: (messageId: string) => void;
  } = {},
) {
  listRequirements.mockResolvedValue({
    items,
    stats: { total: items.length, by_status: {}, by_authority: {}, by_dimension: {} },
    next_cursor: null,
  });
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <RequirementList
        sessionId="session-1"
        selectedId={null}
        onSelect={callbacks.onSelect ?? vi.fn()}
        onLocateSource={callbacks.onLocateSource}
      />
    </QueryClientProvider>,
  );
}

describe("RequirementList source quote", () => {
  beforeEach(() => {
    listRequirements.mockReset();
    listRequirements.mockResolvedValue({
      items: [baseItem],
      stats: { total: 1, by_status: {}, by_authority: {}, by_dimension: {} },
      next_cursor: null,
    });
  });

  afterEach(() => {
    cleanup();
  });

  it("renders the redacted source quote under the requirement title", async () => {
    renderList([baseItem]);

    await waitFor(() =>
      expect(screen.getByText(/REQ-001 · 普通病区 夜班 最低覆盖人数/)).toBeTruthy(),
    );
    expect(screen.getByText(/夜班至少 3 个护士/)).toBeInTheDocument();
  });

  it("does not render a quote block when source_quote is null", async () => {
    renderList([{ ...baseItem, source_quote: null, source_message_id: null }]);

    await waitFor(() =>
      expect(screen.getByText(/REQ-001 · 普通病区 夜班 最低覆盖人数/)).toBeTruthy(),
    );
    expect(screen.queryByText(/夜班至少 3 个护士/)).not.toBeInTheDocument();
  });

  it("locates the source message without selecting the requirement card", async () => {
    const onSelect = vi.fn();
    const onLocateSource = vi.fn();
    renderList([baseItem], { onSelect, onLocateSource });

    await waitFor(() => expect(screen.getByRole("button", { name: "查看原话" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "查看原话" }));

    expect(onLocateSource).toHaveBeenCalledWith("msg-1");
    expect(onSelect).not.toHaveBeenCalled();
  });
});
