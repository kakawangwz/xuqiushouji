import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../client";

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("dev auth client", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: () => null,
        setItem: () => undefined,
        removeItem: () => undefined,
        clear: () => undefined,
      },
    });
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts the selected subject to /auth/dev-login", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({
        access_token: "token",
        expires_in: 3600,
        subject: "zhao.policy",
        display_name: "赵制度核验人",
      }),
    );

    const result = await api.devLogin("zhao.policy");

    expect(result.subject).toBe("zhao.policy");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/dev-login",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ subject: "zhao.policy" }),
      }),
    );
  });

  it("uses the backend default when no subject is given", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({
        access_token: "token",
        expires_in: 3600,
        subject: "wang.nurse",
        display_name: "王护士长",
      }),
    );

    await api.devLogin();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/dev-login",
      expect.objectContaining({ body: "{}" }),
    );
  });

  it("lists dev users from /auth/dev-users", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse([{ subject: "wang.nurse", display_name: "王护士长" }]),
    );

    const users = await api.devUsers();

    expect(users).toEqual([{ subject: "wang.nurse", display_name: "王护士长" }]);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/dev-users",
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("does not expose the password login method", () => {
    expect("login" in api).toBe(false);
  });
});
