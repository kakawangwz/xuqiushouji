import { beforeEach, describe, expect, it } from "vitest";
import { useWorkspaceStore } from "../workspaceStore";

describe("workspaceStore", () => {
  beforeEach(() => {
    useWorkspaceStore.getState().reset();
  });

  it("keeps UI selection only", () => {
    useWorkspaceStore.getState().setSelectedRequirement("req-1");
    useWorkspaceStore.getState().setSelectedMessage("msg-1");
    expect(useWorkspaceStore.getState().selectedRequirementId).toBe("req-1");
    expect(useWorkspaceStore.getState().selectedMessageId).toBe("msg-1");
    useWorkspaceStore.getState().reset();
    expect(useWorkspaceStore.getState().selectedRequirementId).toBeNull();
  });

  it("retains the composer draft across selections", () => {
    useWorkspaceStore.getState().setComposerDraft("夜班至少 3 人");
    useWorkspaceStore.getState().setSelectedRequirement("req-2");
    expect(useWorkspaceStore.getState().composerDraft).toBe("夜班至少 3 人");
  });

  it("clears the pinned message without clearing the draft", () => {
    useWorkspaceStore.getState().setComposerDraft("夜班至少 3 人");
    useWorkspaceStore.getState().setSelectedMessage("msg-1");

    useWorkspaceStore.getState().clearSelectedMessage();

    expect(useWorkspaceStore.getState().selectedMessageId).toBeNull();
    expect(useWorkspaceStore.getState().composerDraft).toBe("夜班至少 3 人");
  });
});
