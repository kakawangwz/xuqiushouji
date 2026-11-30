import { describe, expect, it } from "vitest";
import { parseFrame } from "../sse";

describe("parseFrame", () => {
  it("parses id/event/data", () => {
    const frame = 'id: 42\nevent: requirement.updated\ndata: {"requirement_id":"abc"}';
    expect(parseFrame(frame)).toEqual({
      id: 42,
      event: "requirement.updated",
      data: { requirement_id: "abc" },
    });
  });

  it("ignores keep-alive comments", () => {
    expect(parseFrame(": keep-alive")).toBeNull();
  });

  it("returns null on malformed data", () => {
    expect(parseFrame("id: 1\ndata: {not-json")).toBeNull();
  });

  it("supports multi-line data", () => {
    const frame = "id: 7\nevent: agent.message.completed\ndata: {\"message_id\":\"m1\",\ndata: \"content\":\"hi\"}";
    expect(parseFrame(frame)?.data).toEqual({ message_id: "m1", content: "hi" });
  });
});
