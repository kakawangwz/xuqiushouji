import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { downloadMarkdown } from "../download";

describe("downloadMarkdown", () => {
  const createObjectURL = vi.fn((blob: Blob) => {
    expect(blob).toBeInstanceOf(Blob);
    return "blob:mock-url";
  });
  const revokeObjectURL = vi.fn();

  beforeEach(() => {
    createObjectURL.mockClear();
    revokeObjectURL.mockClear();
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL,
      revokeObjectURL,
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("downloads UTF-8 Markdown through an anchor and revokes the URL", async () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      expect(this.download).toBe("报告_阶段报告_V1_20261201-0905.md");
      expect(this.href).toContain("blob:mock-url");
    });

    downloadMarkdown({
      filename: "报告_阶段报告_V1_20261201-0905.md",
      content: "# 阶段报告\n\n内容",
    });

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    const blob = createObjectURL.mock.calls[0]?.[0] as Blob;
    expect(blob.type).toBe("text/markdown;charset=utf-8");
    const text = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(reader.error);
      reader.readAsText(blob);
    });
    expect(text).toBe("# 阶段报告\n\n内容");
    expect(click).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:mock-url");
  });

  it("revokes the URL even when the anchor click throws", () => {
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {
      throw new Error("click blocked");
    });

    expect(() =>
      downloadMarkdown({ filename: "report.md", content: "content" }),
    ).toThrow("click blocked");
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:mock-url");
  });
});
