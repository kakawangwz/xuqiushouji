import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ConversationPanel } from "../ConversationPanel";
import { useWorkspaceStore } from "../../../shared/state/workspaceStore";

const { sendMessage } = vi.hoisted(() => ({ sendMessage: vi.fn() }));

vi.mock("../../../shared/api/client", () => ({
  api: { sendMessage },
  ApiError: class ApiError extends Error {
    code?: string;
  },
}));

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ConversationPanel
        sessionId="session-1"
        messages={[]}
        sessionStatus="COLLECTING"
        selectedMessageId={useWorkspaceStore.getState().selectedMessageId}
        onSelectMessage={vi.fn()}
      />
    </QueryClientProvider>,
  );
}

describe("ConversationPanel send behavior", () => {
  beforeEach(() => {
    useWorkspaceStore.getState().reset();
    sendMessage.mockReset();
    // jsdom does not implement scrollIntoView; ConversationPanel calls it on mount.
    Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
      configurable: true,
      value: vi.fn(),
    });
  });

  afterEach(() => {
    cleanup();
  });

  it("clears a pinned historical message after a successful send", async () => {
    useWorkspaceStore.getState().setSelectedMessage("msg-old");
    useWorkspaceStore.getState().setComposerDraft("夜班至少 3 人");
    sendMessage.mockResolvedValue({});

    renderPanel();
    fireEvent.click(screen.getByRole("button", { name: /发\s*送/ }));

    await waitFor(() => expect(sendMessage).toHaveBeenCalledWith("session-1", "夜班至少 3 人"));
    await waitFor(() => expect(useWorkspaceStore.getState().selectedMessageId).toBeNull());
    expect(useWorkspaceStore.getState().composerDraft).toBe("");
  });

  it("keeps the historical pin when sending fails", async () => {
    useWorkspaceStore.getState().setSelectedMessage("msg-old");
    useWorkspaceStore.getState().setComposerDraft("夜班至少 3 人");
    sendMessage.mockRejectedValue(new Error("network down"));

    renderPanel();
    fireEvent.click(screen.getByRole("button", { name: /发\s*送/ }));

    await waitFor(() => expect(sendMessage).toHaveBeenCalled());
    expect(useWorkspaceStore.getState().selectedMessageId).toBe("msg-old");
  });
});
