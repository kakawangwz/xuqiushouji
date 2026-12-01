import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RequirementDetailDrawer } from "../RequirementDetail";

const { getRequirement } = vi.hoisted(() => ({ getRequirement: vi.fn() }));

vi.mock("../../../shared/api/client", () => ({
  api: {
    getRequirement,
    confirmRequirement: vi.fn(),
    withdrawRequirement: vi.fn(),
    statusCommand: vi.fn(),
    patchRequirement: vi.fn(),
    verifyAuthority: vi.fn(),
  },
  ApiError: class ApiError extends Error {
    code?: string;
  },
}));

vi.mock("../../../shared/auth/AuthProvider", () => ({
  useAuth: () => ({ hasRole: () => false }),
}));

const detail = {
  requirement_id: "req-1",
  display_no: "REQ-001",
  title: "普通病区 夜班 最低覆盖人数：3 PERSON_PER_SHIFT",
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
  description: "minimum_staff: 普通病区夜班至少 3 个护士",
  scope: {},
  withdrawn_at: null,
  created_at: "2026-12-01T00:00:00Z",
  fields: [
    {
      field_code: "minimum_staff",
      label_zh: "最低覆盖人数",
      raw_value: 3,
      normalized_value: 3,
      display_value: "3 PERSON_PER_SHIFT",
      value_type: "INTEGER",
      unit_code: "PERSON_PER_SHIFT",
      scope: { org_unit_label: "普通病区", shift_label: "夜班" },
      constraint_type: "HARD",
      field_status: "RECORDED",
      critical: true,
    },
  ],
  evidences: [],
  versions: [],
  status_history: [],
  confirmations: [],
  authority_verifications: [],
  conflicts: [],
  follow_ups: [],
};

describe("RequirementDetailDrawer field display", () => {
  beforeEach(() => {
    getRequirement.mockReset();
    getRequirement.mockResolvedValue(detail);
  });

  afterEach(() => {
    cleanup();
  });

  it("shows the server display value and scope", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <RequirementDetailDrawer
          requirementId="req-1"
          onClose={vi.fn()}
          onLocateSource={vi.fn()}
        />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(getRequirement).toHaveBeenCalledWith("req-1"));
    expect(await screen.findByText("3 PERSON_PER_SHIFT")).toBeInTheDocument();
    expect(
      screen.getByText("范围：组织单元：普通病区 / 班次：夜班"),
    ).toBeInTheDocument();
  });
});
