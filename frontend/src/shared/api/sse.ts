// SSE via fetch + ReadableStream so the Authorization header can be sent.
// Events are notifications only: the caller refetches REST snapshots.

import { API_BASE, getToken } from "./client";
import type { SseEvent } from "./types";

export type SseState = "CONNECTING" | "OPEN" | "RECONNECTING" | "CLOSED";

export interface SseHandlers {
  onEvent: (event: SseEvent) => void;
  onState?: (state: SseState) => void;
  onResetRequired?: () => void;
}

const MAX_BACKOFF_MS = 15_000;

export function parseFrame(frame: string): SseEvent | null {
  let id = 0;
  let event = "message";
  const dataLines: string[] = [];
  for (const line of frame.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    const separator = line.indexOf(":");
    if (separator < 0) continue;
    const field = line.slice(0, separator);
    const value = line.slice(separator + 1).trimStart();
    if (field === "id") id = Number(value);
    else if (field === "event") event = value;
    else if (field === "data") dataLines.push(value);
  }
  if (!dataLines.length) return null;
  try {
    const parsed: unknown = JSON.parse(dataLines.join("\n"));
    return { id, event, data: (parsed ?? {}) as Record<string, unknown> };
  } catch {
    return null;
  }
}

export function subscribeSessionEvents(
  sessionId: string,
  handlers: SseHandlers,
): () => void {
  let closed = false;
  let controller: AbortController | null = null;
  let lastEventId = 0;
  let attempt = 0;
  let timer: number | undefined;

  const connect = async (): Promise<void> => {
    if (closed) return;
    handlers.onState?.(attempt === 0 ? "CONNECTING" : "RECONNECTING");
    controller = new AbortController();
    try {
      const headers: Record<string, string> = { Accept: "text/event-stream" };
      const token = getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
      if (lastEventId > 0) headers["Last-Event-ID"] = String(lastEventId);
      const response = await fetch(`${API_BASE}/sessions/${sessionId}/events`, {
        headers,
        credentials: "include",
        signal: controller.signal,
      });
      if (!response.ok || !response.body) throw new Error(`SSE ${response.status}`);
      handlers.onState?.("OPEN");
      attempt = 0;
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done || closed) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary = buffer.indexOf("\n\n");
        while (boundary >= 0) {
          const frame = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const event = parseFrame(frame);
          if (event) {
            if (event.event === "reset_required") handlers.onResetRequired?.();
            if (event.id > lastEventId) lastEventId = event.id;
            handlers.onEvent(event);
          }
          boundary = buffer.indexOf("\n\n");
        }
      }
    } catch {
      // fall through to reconnect
    }
    if (closed) return;
    handlers.onState?.("RECONNECTING");
    attempt += 1;
    const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** Math.min(attempt, 4));
    timer = window.setTimeout(() => void connect(), delay);
  };

  void connect();

  return () => {
    closed = true;
    handlers.onState?.("CLOSED");
    if (timer) window.clearTimeout(timer);
    controller?.abort();
  };
}
