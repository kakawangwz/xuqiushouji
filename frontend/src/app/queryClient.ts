import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      retry: (failureCount, error) => {
        const status = (error as { status?: number }).status;
        if (status === 401 || status === 403 || status === 404) return false;
        return failureCount < 2;
      },
      refetchOnWindowFocus: false,
    },
  },
});

export const queryKeys = {
  me: ["me"] as const,
  sessions: (cursor?: string) => ["sessions", cursor ?? "first"] as const,
  session: (sessionId: string) => ["session", sessionId] as const,
  restore: (sessionId: string) => ["restore", sessionId] as const,
  messages: (sessionId: string) => ["messages", sessionId] as const,
  requirements: (sessionId: string, filters: object) =>
    ["requirements", sessionId, filters] as const,
  requirement: (requirementId: string) => ["requirement", requirementId] as const,
  versions: (requirementId: string) => ["versions", requirementId] as const,
  analysis: (messageId: string) => ["analysis", messageId] as const,
  questionPlan: (sessionId: string) => ["question-plan", sessionId] as const,
  conflicts: (sessionId: string) => ["conflicts", sessionId] as const,
  followUps: (sessionId: string) => ["follow-ups", sessionId] as const,
  reports: (sessionId: string) => ["reports", sessionId] as const,
  reportMarkdown: (reportId: string) => ["report-markdown", reportId] as const,
};
