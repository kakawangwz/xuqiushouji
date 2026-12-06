import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useWorkspaceStore } from "../../../shared/state/workspaceStore";
import { WorkspacePage } from "../WorkspacePage";

interface ConversationPanelProps {
  messages?: { message_id: string; message_order: number }[];
}

interface RequirementListProps {
  onSelect?: (requirement: unknown) => void;
  onLocateSource?: (messageId: string) => void;
}

interface IntentPanelProps {
  messageId: string | null;
  isPinned?: boolean;
  hasNewer?: boolean;
  onReturnLatest?: () => void;
}

const mocks = vi.hoisted(() => ({
  sessionId: "session-1",
  getSession: vi.fn(),
  listMessages: vi.fn(),
  subscribe: vi.fn(),
  unsubscribe: vi.fn(),
  conversationProps: [] as ConversationPanelProps[],
  requirementListProps: [] as RequirementListProps[],
  intentPanelProps: [] as IntentPanelProps[],
  handlers: null as null | { onEvent?: (event: { event: string }) => void },
}));

vi.mock("react-router-dom", () => ({
  useParams: () => ({ sessionId: mocks.sessionId }),
  useNavigate: () => vi.fn(),
}));

vi.mock("../../../shared/api/client", () => ({
  api: {
    getSession: mocks.getSession,
    listMessages: mocks.listMessages,
  },
}));

vi.mock("../../../shared/api/sse", () => ({
  subscribeSessionEvents: mocks.subscribe,
}));

vi.mock("../../requirements/RequirementList", () => ({
  RequirementList: (props: RequirementListProps) => {
    mocks.requirementListProps.push(props);
    return null;
  },
}));
vi.mock("../../requirements/RequirementDetail", () => ({
  RequirementDetailDrawer: () => null,
}));
vi.mock("../../conversation/ConversationPanel", () => ({
  ConversationPanel: (props: ConversationPanelProps) => {
    mocks.conversationProps.push(props);
    return null;
  },
}));
vi.mock("../../conversation/DialogueControls", () => ({ DialogueControls: () => null }));
vi.mock("../../conversation/QuestionPlanPanel", () => ({ QuestionPlanPanel: () => null }));
vi.mock("../../conflicts/ConflictPanel", () => ({ ConflictPanel: () => null }));
vi.mock("../../reports/ReportPanel", () => ({ ReportPanel: () => null }));
vi.mock("../../analysis/IntentPanel", () => ({
  IntentPanel: (props: IntentPanelProps) => {
    mocks.intentPanelProps.push(props);
    return null;
  },
}));

const messages = [
  { message_id: "msg-a", message_order: 1, sender_type: "USER" as const },
  { message_id: "msg-a-reply", message_order: 2, sender_type: "ASSISTANT" as const },
  { message_id: "msg-b", message_order: 3, sender_type: "USER" as const },
];

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <WorkspacePage />
    </QueryClientProvider>,
  );
}

describe("WorkspacePage", () => {
  beforeEach(() => {
    useWorkspaceStore.getState().reset();
    mocks.sessionId = "session-1";
    mocks.getSession.mockReset();
    mocks.listMessages.mockReset();
    mocks.subscribe.mockReset();
    mocks.unsubscribe.mockReset();
    mocks.getSession.mockResolvedValue({
      title: "测试会话",
      status: "COLLECTING",
      revision: 1,
      question_plan_revision: 1,
      template_code: "hospital_roster_general",
      template_version: "1.0.0",
    });
    mocks.listMessages.mockResolvedValue({ items: messages, next_cursor: null });
    mocks.subscribe.mockReturnValue(mocks.unsubscribe);
    mocks.conversationProps.length = 0;
    mocks.requirementListProps.length = 0;
    mocks.intentPanelProps.length = 0;
    mocks.handlers = null;
  });

  afterEach(() => {
    cleanup();
  });

  it("locates a requirement source message", async () => {
    renderPage();

    await waitFor(() => expect(mocks.requirementListProps.length).toBeGreaterThan(0));

    act(() => {
      mocks.requirementListProps.at(-1)?.onLocateSource?.("msg-b");
    });

    await waitFor(() => expect(useWorkspaceStore.getState().selectedMessageId).toBe("msg-b"));
  });

  it("follows the latest user message by default", async () => {
    renderPage();

    await waitFor(() => expect(mocks.intentPanelProps.length).toBeGreaterThan(0));
    const props = mocks.intentPanelProps.at(-1);
    expect(props?.messageId).toBe("msg-b");
    expect(props?.isPinned).toBe(false);
  });

  it("pins a historical message and returns to latest", async () => {
    renderPage();

    await waitFor(() => expect(mocks.intentPanelProps.length).toBeGreaterThan(0));

    act(() => {
      useWorkspaceStore.getState().setSelectedMessage("msg-a");
    });

    await waitFor(() => {
      const props = mocks.intentPanelProps.at(-1);
      expect(props?.messageId).toBe("msg-a");
      expect(props?.isPinned).toBe(true);
      expect(props?.hasNewer).toBe(true);
    });

    act(() => {
      mocks.intentPanelProps.at(-1)?.onReturnLatest?.();
    });

    await waitFor(() => {
      const props = mocks.intentPanelProps.at(-1);
      expect(props?.messageId).toBe("msg-b");
      expect(props?.isPinned).toBe(false);
    });
  });

  it("loads all message pages and keeps the full ordered history", async () => {
    const firstPage = Array.from({ length: 50 }, (_, index) => ({
      message_id: `msg-${index + 1}`,
      message_order: index + 1,
    }));
    const secondPage = Array.from({ length: 30 }, (_, index) => ({
      message_id: `msg-${index + 51}`,
      message_order: index + 51,
    }));
    mocks.listMessages.mockImplementation((_sessionId: string, cursor?: string) =>
      Promise.resolve(
        cursor === "page-2"
          ? { items: secondPage, next_cursor: null }
          : { items: firstPage, next_cursor: "page-2" },
      ),
    );

    renderPage();

    await waitFor(() =>
      expect(mocks.listMessages).toHaveBeenCalledWith("session-1", "page-2", 100),
    );
    await waitFor(() => {
      const loaded = mocks.conversationProps.at(-1)?.messages ?? [];
      expect(loaded).toHaveLength(80);
      expect(loaded[0]?.message_id).toBe("msg-1");
      expect(loaded.at(-1)?.message_id).toBe("msg-80");
    });
  });

  it("refetches the full history after SSE and keeps earlier messages", async () => {
    let calls = 0;
    mocks.listMessages.mockImplementation(() => {
      calls += 1;
      return Promise.resolve({
        items: calls === 1 ? [messages[0]] : messages,
        next_cursor: null,
      });
    });
    mocks.subscribe.mockImplementation(
      (_sessionId: string, handlers: { onEvent?: (event: { event: string }) => void }) => {
        mocks.handlers = handlers;
        return mocks.unsubscribe;
      },
    );

    renderPage();

    await waitFor(() =>
      expect(mocks.conversationProps.at(-1)?.messages ?? []).toHaveLength(1),
    );

    act(() => {
      mocks.handlers?.onEvent?.({ event: "agent.message.completed" });
    });

    await waitFor(() => {
      const loaded = mocks.conversationProps.at(-1)?.messages ?? [];
      expect(loaded).toHaveLength(3);
      expect(loaded.map((item) => item.message_id)).toContain("msg-a");
    });
  });

  it("stops retrying after a failed next page and shows a retry action", async () => {
    let calls = 0;
    mocks.listMessages.mockImplementation((_sessionId: string, cursor?: string) => {
      calls += 1;
      if (cursor === "page-2") {
        return Promise.reject(new Error("page failed"));
      }
      return Promise.resolve({
        items: [{ message_id: "msg-a", message_order: 1 }],
        next_cursor: "page-2",
      });
    });

    renderPage();

    await waitFor(() =>
      expect(screen.getByText("部分历史消息加载失败。")).toBeInTheDocument(),
    );
    expect(calls).toBe(2);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(calls).toBe(2);
    expect(screen.getByRole("button", { name: "重试加载更多" })).toBeInTheDocument();
  });

  it("clears the pinned message on session change without clearing draft or requirement", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const view = render(
      <QueryClientProvider client={queryClient}>
        <WorkspacePage />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(mocks.subscribe).toHaveBeenCalled());

    useWorkspaceStore.getState().setSelectedMessage("msg-a");
    useWorkspaceStore.getState().setSelectedRequirement("req-a");
    useWorkspaceStore.getState().setComposerDraft("夜班至少 3 人");
    useWorkspaceStore.getState().setActiveTab("reports");

    mocks.sessionId = "session-2";
    view.rerender(
      <QueryClientProvider client={queryClient}>
        <WorkspacePage />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(mocks.getSession).toHaveBeenCalledWith("session-2"));
    await waitFor(() => expect(useWorkspaceStore.getState().selectedMessageId).toBeNull());

    expect(useWorkspaceStore.getState().selectedRequirementId).toBe("req-a");
    expect(useWorkspaceStore.getState().composerDraft).toBe("夜班至少 3 人");
    expect(useWorkspaceStore.getState().activeTab).toBe("reports");
  });
});
