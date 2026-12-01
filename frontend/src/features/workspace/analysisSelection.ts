import type { MessageDto } from "../../shared/api/types";

type MessageRef = Pick<MessageDto, "message_id" | "sender_type">;

/**
 * Resolve which message's analysis the right-hand panel should show.
 *
 * A non-null selectedMessageId pins a historical message, but only when that
 * message belongs to the current session's loaded message list. A stale id
 * from another session (or a filtered-out page) falls back to the latest user
 * message instead of requesting a cross-session analysis.
 */
export function deriveAnalysisSelection({
  selectedMessageId,
  messages,
}: {
  selectedMessageId: string | null;
  messages: MessageRef[];
}) {
  const selectedInSession =
    selectedMessageId &&
    messages.some(
      (item) => item.message_id === selectedMessageId && item.sender_type === "USER",
    )
      ? selectedMessageId
      : null;
  const latestUserMessageId =
    [...messages].reverse().find((item) => item.sender_type === "USER")?.message_id ?? null;

  return {
    selectedInSession,
    latestUserMessageId,
    analysisMessageId: selectedInSession ?? latestUserMessageId,
  };
}
