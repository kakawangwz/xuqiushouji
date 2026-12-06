import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SessionListPage } from "../SessionListPage";

const mocks = vi.hoisted(() => ({
  listSessions: vi.fn(),
  switchUser: vi.fn(),
  navigate: vi.fn(),
}));

vi.mock("../../../shared/api/client", () => ({
  api: {
    listSessions: mocks.listSessions,
  },
}));

vi.mock("../../../shared/auth/AuthProvider", () => ({
  useAuth: () => ({
    me: { display_name: "王护士长" },
    users: [
      { subject: "wang.nurse", display_name: "王护士长" },
      { subject: "zhao.policy", display_name: "赵制度核验人" },
    ],
    currentSubject: "wang.nurse",
    switchUser: mocks.switchUser,
    hasRole: () => false,
  }),
}));

vi.mock("react-router-dom", () => ({
  useNavigate: () => mocks.navigate,
}));

vi.mock("../ScenarioSelector", () => ({
  ScenarioSelector: () => null,
}));

describe("SessionListPage user switcher", () => {
  beforeEach(() => {
    mocks.listSessions.mockReset();
    mocks.switchUser.mockReset();
    mocks.navigate.mockReset();
    mocks.listSessions.mockResolvedValue({ items: [], next_cursor: null });
    mocks.switchUser.mockResolvedValue(undefined);
  });

  afterEach(() => {
    cleanup();
  });

  it("shows the current demo user in a switch-user dropdown", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <SessionListPage />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(mocks.listSessions).toHaveBeenCalled());
    const switcher = screen.getByRole("combobox", { name: "切换用户" });
    expect(switcher).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "退出" })).not.toBeInTheDocument();
  });
});
