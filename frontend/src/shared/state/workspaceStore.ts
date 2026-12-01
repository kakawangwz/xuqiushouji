// Temporary UI state only (selection, panel visibility, draft). Business state
// always comes from REST snapshots via TanStack Query.

import { create } from "zustand";

export type WorkspaceTab = "requirements" | "conflicts" | "follow-ups" | "reports" | "admin";

interface WorkspaceState {
  selectedRequirementId: string | null;
  /**
   * null means "follow the latest user message". A non-null id pins the
   * analysis panel to that historical message until the user returns to latest.
   */
  selectedMessageId: string | null;
  selectedAnalysisId: string | null;
  activeTab: WorkspaceTab;
  composerDraft: string;
  showQuestionPlan: boolean;
  setSelectedRequirement: (id: string | null) => void;
  setSelectedMessage: (id: string | null) => void;
  clearSelectedMessage: () => void;
  setSelectedAnalysis: (id: string | null) => void;
  setActiveTab: (tab: WorkspaceTab) => void;
  setComposerDraft: (draft: string) => void;
  toggleQuestionPlan: () => void;
  reset: () => void;
}

export const useWorkspaceStore = create<WorkspaceState>((set) => ({
  selectedRequirementId: null,
  selectedMessageId: null,
  selectedAnalysisId: null,
  activeTab: "requirements",
  composerDraft: "",
  showQuestionPlan: true,
  setSelectedRequirement: (id) => set({ selectedRequirementId: id }),
  setSelectedMessage: (id) => set({ selectedMessageId: id }),
  clearSelectedMessage: () => set({ selectedMessageId: null }),
  setSelectedAnalysis: (id) => set({ selectedAnalysisId: id }),
  setActiveTab: (tab) => set({ activeTab: tab }),
  setComposerDraft: (draft) => set({ composerDraft: draft }),
  toggleQuestionPlan: () => set((state) => ({ showQuestionPlan: !state.showQuestionPlan })),
  reset: () =>
    set({
      selectedRequirementId: null,
      selectedMessageId: null,
      selectedAnalysisId: null,
      activeTab: "requirements",
      composerDraft: "",
      showQuestionPlan: true,
    }),
}));
