import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "../AuthProvider";

const mocks = vi.hoisted(() => ({
  state: { token: null as string | null },
  devLogin: vi.fn(),
  devUsers: vi.fn(),
  me: vi.fn(),
}));

vi.mock("../../api/client", () => ({
  api: {
    devLogin: mocks.devLogin,
    devUsers: mocks.devUsers,
    me: mocks.me,
  },
  getToken: () => mocks.state.token,
  setToken: (token: string) => {
    mocks.state.token = token;
  },
  clearToken: () => {
    mocks.state.token = null;
  },
}));

function Probe() {
  const { me, users, currentSubject, loading, error, retry, switchUser } = useAuth();
  return (
    <div>
      <span data-testid="loading">{String(loading)}</span>
      <span data-testid="me">{me?.display_name ?? "none"}</span>
      <span data-testid="subject">{currentSubject ?? "none"}</span>
      <span data-testid="users">{users.map((user) => user.subject).join(",")}</span>
      <span data-testid="error">{error ?? "none"}</span>
      <button onClick={retry}>retry</button>
      <button onClick={() => void switchUser("zhao.policy")}>switch</button>
    </div>
  );
}

function renderProvider() {
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
}

const ME = {
  user_id: "u1",
  tenant_id: "t1",
  display_name: "王护士长",
  roles: ["BUSINESS_USER"],
  scopes: [],
};
const ZHAO_ME = { ...ME, user_id: "u2", display_name: "赵制度核验人", roles: ["POLICY_VERIFIER"] };
const USERS = [
  { subject: "wang.nurse", display_name: "王护士长" },
  { subject: "zhao.policy", display_name: "赵制度核验人" },
];

describe("AuthProvider", () => {
  beforeEach(() => {
    mocks.state.token = null;
    mocks.devLogin.mockReset();
    mocks.devUsers.mockReset();
    mocks.me.mockReset();
    mocks.devUsers.mockResolvedValue(USERS);
    mocks.me.mockResolvedValue(ME);
    mocks.devLogin.mockResolvedValue({
      access_token: "dev-token",
      expires_in: 3600,
      subject: "wang.nurse",
      display_name: "王护士长",
    });
    window.history.replaceState({}, "", "/sessions");
  });

  afterEach(() => {
    cleanup();
  });

  it("auto logs in with the backend default when no token or ?as= exists", async () => {
    renderProvider();

    await waitFor(() => expect(screen.getByTestId("me")).toHaveTextContent("王护士长"));
    expect(mocks.devLogin).toHaveBeenCalledWith();
    expect(screen.getByTestId("subject")).toHaveTextContent("wang.nurse");
    expect(screen.getByTestId("users")).toHaveTextContent("wang.nurse,zhao.policy");
  });

  it("uses ?as= and removes the parameter after login", async () => {
    window.history.replaceState({}, "", "/sessions?as=zhao.policy");
    mocks.state.token = "old-token";
    mocks.devLogin.mockResolvedValue({
      access_token: "zhao-token",
      expires_in: 3600,
      subject: "zhao.policy",
      display_name: "赵制度核验人",
    });
    mocks.me.mockResolvedValue(ZHAO_ME);

    renderProvider();

    await waitFor(() => expect(screen.getByTestId("me")).toHaveTextContent("赵制度核验人"));
    expect(mocks.devLogin).toHaveBeenCalledWith("zhao.policy");
    expect(mocks.state.token).toBe("zhao-token");
    expect(window.location.search).toBe("");
  });

  it("reuses an existing token without dev login", async () => {
    mocks.state.token = "existing";
    renderProvider();

    await waitFor(() => expect(screen.getByTestId("me")).toHaveTextContent("王护士长"));
    expect(mocks.devLogin).not.toHaveBeenCalled();
    expect(mocks.me).toHaveBeenCalled();
  });

  it("shows an error and retries after a failed automatic login", async () => {
    mocks.devLogin
      .mockRejectedValueOnce(new Error("dev login unavailable"))
      .mockResolvedValueOnce({
        access_token: "retry-token",
        expires_in: 3600,
        subject: "wang.nurse",
        display_name: "王护士长",
      });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("error")).toHaveTextContent("dev login unavailable"),
    );
    fireEvent.click(screen.getByRole("button", { name: "retry" }));
    await waitFor(() => expect(screen.getByTestId("me")).toHaveTextContent("王护士长"));
    expect(mocks.devLogin).toHaveBeenCalledTimes(2);
  });

  it("switches users by clearing the token and logging in again", async () => {
    renderProvider();
    await waitFor(() => expect(screen.getByTestId("me")).toHaveTextContent("王护士长"));

    mocks.devLogin.mockResolvedValueOnce({
      access_token: "zhao-token",
      expires_in: 3600,
      subject: "zhao.policy",
      display_name: "赵制度核验人",
    });
    mocks.me.mockResolvedValueOnce(ZHAO_ME);
    fireEvent.click(screen.getByRole("button", { name: "switch" }));

    await waitFor(() => expect(screen.getByTestId("me")).toHaveTextContent("赵制度核验人"));
    expect(mocks.devLogin).toHaveBeenLastCalledWith("zhao.policy");
    expect(screen.getByTestId("subject")).toHaveTextContent("zhao.policy");
  });
});
