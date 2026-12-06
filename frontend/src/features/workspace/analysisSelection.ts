import type { MessageDto } from "../../shared/api/types";

export interface AnalysisSelection {
  messageId: string | null;
  latestUserMessageId: string | null;
  isPinned: boolean;
}

/** `selectedMessageId === null` means "follow the latest user message". */
export function selectAnalysisMessage(
  selectedMessageId: string | null,
  messages: MessageDto[],
): AnalysisSelection {
  const latestUserMessageId =
    [...messages].reverse().find((message) => message.sender_type === "USER")?.message_id ?? null;
  const messageId = selectedMessageId ?? latestUserMessageId;
  return {
    messageId,
    latestUserMessageId,
    isPinned: Boolean(
      selectedMessageId && selectedMessageId !== latestUserMessageId,
    ),
  };
}
