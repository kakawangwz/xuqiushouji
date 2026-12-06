import { describe, expect, it } from "vitest";
import type { MessageDto } from "../../../shared/api/types";
import { selectAnalysisMessage } from "../analysisSelection";

const messages = [
  { message_id: "msg-a", message_order: 1, sender_type: "USER" },
  { message_id: "msg-a-reply", message_order: 2, sender_type: "ASSISTANT" },
  { message_id: "msg-b", message_order: 3, sender_type: "USER" },
] as MessageDto[];

describe("selectAnalysisMessage", () => {
  it("follows the latest user message when nothing is pinned", () => {
    expect(selectAnalysisMessage(null, messages)).toEqual({
      messageId: "msg-b",
      latestUserMessageId: "msg-b",
      isPinned: false,
    });
  });

  it("keeps a historical pin and reports it", () => {
    expect(selectAnalysisMessage("msg-a", messages)).toEqual({
      messageId: "msg-a",
      latestUserMessageId: "msg-b",
      isPinned: true,
    });
  });

  it("does not treat the latest user message as pinned", () => {
    expect(selectAnalysisMessage("msg-b", messages)).toEqual({
      messageId: "msg-b",
      latestUserMessageId: "msg-b",
      isPinned: false,
    });
  });

  it("returns null when there is no user message", () => {
    expect(
      selectAnalysisMessage(null, [
        { message_id: "assistant-1", message_order: 1, sender_type: "ASSISTANT" },
      ] as MessageDto[]),
    ).toEqual({
      messageId: null,
      latestUserMessageId: null,
      isPinned: false,
    });
  });
});
