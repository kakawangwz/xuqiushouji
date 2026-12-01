import { act, cleanup, render, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useWorkspaceStore } from "../../../shared/state/workspaceStore";
import { deriveAnalysisSelection } from "../analysisSelection";
import { WorkspacePage } from "../WorkspacePage";

interface AnalysisPanelProps {
  messageId: string | null;
  isPinned?: boolean;
  hasNewer?: boolean;
  onReturnLatest?: () => void;
}

interface RequirementListProps {
  onSelect?: (requirement: unknown) => void;
  onLocateSource?: (messageId: string) => void;
}

const mocks = vi.hoisted(() => ({
  sessionId: "session-1",
  getSession: vi.fn(),
  listMessages: vi.fn(),
  subscribe: vi.fn(),
  unsubscribe: vi.fn(),
  analysisPanelProps: [] as AnalysisPanelProps[],
  requirementListProps: [] as RequirementListProps[],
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
vi.mock("../../conversation/ConversationPanel", () => ({ ConversationPanel: () => null }));
vi.mock("../../conversation/DialogueControls", () => ({ DialogueControls: () => null }));
vi.mock("../../conversation/QuestionPlanPanel", () => ({ QuestionPlanPanel: () => null }));
vi.mock("../../analysis/AnalysisPanel", () => ({
  AnalysisPanel: (props: AnalysisPanelProps) => {
    mocks.analysisPanelProps.push(props);
    return null;
  },
}));
vi.mock("../../conflicts/ConflictPanel", () => ({ ConflictPanel: () => null }));
vi.mock("../../reports/ReportPanel", () => ({ ReportPanel: () => null }));

const messages = [
  { message_id: "msg-a", sender_type: "USER" as const },
  { message_id: "msg-a-reply", sender_type: "ASSISTANT" as const },
  { message_id: "msg-b", sender_type: "USER" as const },
];

describe("deriveAnalysisSelection", () => {
  it("follows the latest user message when nothing is pinned", () => {
    const result = deriveAnalysisSelection({ selectedMessageId: null, messages });

    expect(result.selectedInSession).toBeNull();
    expect(result.latestUserMessageId).toBe("msg-b");
    expect(result.analysisMessageId).toBe("msg-b");
  });

  it("pins a selected user message from the current session", () => {
    const result = deriveAnalysisSelection({ selectedMessageId: "msg-a", messages });

    expect(result.selectedInSession).toBe("msg-a");
    expect(result.analysisMessageId).toBe("msg-a");
  });

  it("ignores a stale selection from another session", () => {
    const result = deriveAnalysisSelection({
      selectedMessageId: "msg-from-another-session",
      messages,
    });

    expect(result.selectedInSession).toBeNull();
    expect(result.analysisMessageId).toBe("msg-b");
  });

  it("ignores an assistant message as a pinned analysis target", () => {
    const result = deriveAnalysisSelection({ selectedMessageId: "msg-a-reply", messages });

    expect(result.selectedInSession).toBeNull();
    expect(result.analysisMessageId).toBe("msg-b");
  });

  it("returns null when the session has no user messages", () => {
    const result = deriveAnalysisSelection({
      selectedMessageId: null,
      messages: [{ message_id: "assistant-only", sender_type: "ASSISTANT" as const }],
    });

    expect(result.latestUserMessageId).toBeNull();
    expect(result.analysisMessageId).toBeNull();
  });
});

describe("WorkspacePage session reset", () => {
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
    mocks.listMessages.mockResolvedValue({ items: messages });
    mocks.subscribe.mockReturnValue(mocks.unsubscribe);
    mocks.analysisPanelProps.length = 0;
    mocks.requirementListProps.length = 0;
  });

  afterEach(() => {
    cleanup();
  });

  it("locates a requirement source message and shows its analysis", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <WorkspacePage />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(mocks.requirementListProps.length).toBeGreaterThan(0));

    act(() => {
      mocks.requirementListProps.at(-1)?.onLocateSource?.("msg-b");
    });

    await waitFor(() =>
      expect(useWorkspaceStore.getState().selectedMessageId).toBe("msg-b"),
    );
    await waitFor(() =>
      expect(mocks.analysisPanelProps.at(-1)?.messageId).toBe("msg-b"),
    );
  });

  it("wires pinned/newer props and returns to latest", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <WorkspacePage />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(mocks.subscribe).toHaveBeenCalled());

    act(() => {
      useWorkspaceStore.getState().setSelectedMessage("msg-a");
    });

    await waitFor(() => {
      const latest = mocks.analysisPanelProps.at(-1);
      expect(latest?.messageId).toBe("msg-a");
      expect(latest?.isPinned).toBe(true);
      expect(latest?.hasNewer).toBe(true);
    });

    act(() => {
      mocks.analysisPanelProps.at(-1)?.onReturnLatest?.();
    });

    await waitFor(() => expect(useWorkspaceStore.getState().selectedMessageId).toBeNull());
    await waitFor(() => {
      const latest = mocks.analysisPanelProps.at(-1);
      expect(latest?.messageId).toBe("msg-b");
      expect(latest?.isPinned).toBe(false);
      expect(latest?.hasNewer).toBe(false);
    });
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
