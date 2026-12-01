import { describe, expect, it } from "vitest";
import { buildReportFilename } from "../reportFilename";

const generatedAt = new Date(2026, 11, 1, 9, 5);

describe("buildReportFilename", () => {
  it("sanitizes illegal filename characters and includes type/version", () => {
    const filename = buildReportFilename({
      sessionTitle: '某病区/排班:需求*?"<>|',
      reportType: "STAGE",
      reportVersion: 2,
      generatedAt,
      reportId: "report-1",
    });

    expect(filename).not.toMatch(/[\\/:*?"<>|]/);
    expect(filename).toContain("阶段报告");
    expect(filename).toContain("V2");
    expect(filename).toMatch(/\.md$/);
    expect(filename).toContain("20261201-0905");
  });

  it("falls back to the report id when the title is empty", () => {
    const filename = buildReportFilename({
      sessionTitle: "   ",
      reportType: "FINAL",
      reportVersion: 1,
      generatedAt,
      reportId: "abc-123",
    });

    expect(filename.startsWith("report-abc-123_最终报告_V1_")).toBe(true);
    expect(filename).toMatch(/\.md$/);
  });

  it("preserves Chinese characters and truncates very long titles", () => {
    const filename = buildReportFilename({
      sessionTitle: "住院病区护理排班".repeat(20),
      reportType: "CHANGE",
      reportVersion: 3,
      generatedAt,
      reportId: "report-1",
    });

    expect(filename).toContain("住院病区护理排班");
    expect(filename).toContain("变更报告");
    expect(filename).toContain("V3");
    const titlePart = filename.split("_变更报告_")[0] ?? "";
    expect(Array.from(titlePart)).toHaveLength(80);
  });

  it("removes trailing dots and spaces from the title", () => {
    const filename = buildReportFilename({
      sessionTitle: "需求报告...   ",
      reportType: "STAGE",
      reportVersion: 1,
      generatedAt,
      reportId: "report-1",
    });

    expect(filename.startsWith("需求报告_阶段报告_V1_")).toBe(true);
  });

  it("uses the enum value when an unknown report type is supplied", () => {
    const filename = buildReportFilename({
      sessionTitle: "测试",
      reportType: "UNKNOWN" as never,
      reportVersion: 1,
      generatedAt,
      reportId: "report-1",
    });

    expect(filename).toContain("_UNKNOWN_V1_");
  });
});
