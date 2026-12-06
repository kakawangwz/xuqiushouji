import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { message } from "antd";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ReportPanel } from "../ReportPanel";

const mocks = vi.hoisted(() => ({
  listReports: vi.fn(),
  getReportMarkdown: vi.fn(),
  requestReport: vi.fn(),
  getReportRequest: vi.fn(),
  downloadMarkdown: vi.fn(),
}));

vi.mock("../../../shared/api/client", () => ({
  api: {
    listReports: mocks.listReports,
    getReportMarkdown: mocks.getReportMarkdown,
    requestReport: mocks.requestReport,
    getReportRequest: mocks.getReportRequest,
  },
}));

vi.mock("../download", () => ({ downloadMarkdown: mocks.downloadMarkdown }));

const report = {
  report_id: "report-1",
  session_id: "session-1",
  report_type: "STAGE" as const,
  report_version: 1,
  snapshot_revision: 1,
  snapshot_hash: "snapshot-hash",
  content_hash: "content-hash",
  status: "READY",
  generated_by: "user-1",
  generated_at: "2026-12-01T01:05:00Z",
  unresolved_total: 0,
  collection_complete: false,
};

const previewMarkdown = {
  report_id: "report-1",
  report_version: 1,
  content_md: "# 阶段报告\n内容",
  content_hash: "content-hash",
};

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ReportPanel sessionId="session-1" sessionTitle="测试会话" />
    </QueryClientProvider>,
  );
}

describe("ReportPanel Markdown download", () => {
  beforeEach(() => {
    mocks.listReports.mockReset();
    mocks.getReportMarkdown.mockReset();
    mocks.requestReport.mockReset();
    mocks.getReportRequest.mockReset();
    mocks.downloadMarkdown.mockReset();

    mocks.listReports.mockResolvedValue([report]);
    mocks.getReportMarkdown.mockResolvedValue(previewMarkdown);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("downloads fresh server Markdown from the preview modal", async () => {
    renderPanel();

    await waitFor(() => expect(screen.getByRole("button", { name: "预览 Markdown" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "预览 Markdown" }));

    await waitFor(() => expect(screen.getByText(/# 阶段报告/)).toBeTruthy());
    const downloadButton = screen.getByRole("button", {
      name: "下载 阶段报告 V1 Markdown",
    });
    expect(downloadButton).toHaveAttribute("aria-label", "下载 阶段报告 V1 Markdown");
    downloadButton.focus();
    expect(downloadButton).toHaveFocus();
    fireEvent.click(downloadButton);

    await waitFor(() => expect(mocks.downloadMarkdown).toHaveBeenCalledTimes(1));
    const call = mocks.downloadMarkdown.mock.calls[0]?.[0] as {
      filename: string;
      content: string;
    };
    expect(call.filename).toContain("测试会话_阶段报告_V1_");
    expect(call.filename.endsWith(".md")).toBe(true);
    expect(call.content).toBe("# 阶段报告\n内容");

    // One fetch for the preview query, one fresh fetch for the download itself.
    expect(mocks.getReportMarkdown).toHaveBeenCalledTimes(2);
    expect(mocks.getReportMarkdown).toHaveBeenLastCalledWith("report-1");
  });

  it("shows an error and does not download when the fresh fetch fails", async () => {
    const errorSpy = vi.spyOn(message, "error").mockImplementation(() => undefined as never);
    mocks.getReportMarkdown
      .mockResolvedValueOnce(previewMarkdown)
      .mockRejectedValueOnce(new Error("download failed"));

    renderPanel();
    await waitFor(() => expect(screen.getByRole("button", { name: "预览 Markdown" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "预览 Markdown" }));
    await waitFor(() => expect(screen.getByText(/# 阶段报告/)).toBeTruthy());

    fireEvent.click(
      screen.getByRole("button", { name: "下载 阶段报告 V1 Markdown" }),
    );

    await waitFor(() => expect(mocks.getReportMarkdown).toHaveBeenCalledTimes(2));
    expect(mocks.downloadMarkdown).not.toHaveBeenCalled();
    expect(errorSpy).toHaveBeenCalledWith("download failed");
  });

  it("disables the download button while the fresh fetch is pending", async () => {
    let resolveDownload!: (value: typeof previewMarkdown) => void;
    const pending = new Promise<typeof previewMarkdown>((resolve) => {
      resolveDownload = resolve;
    });
    mocks.getReportMarkdown.mockResolvedValueOnce(previewMarkdown).mockReturnValueOnce(pending);

    renderPanel();
    await waitFor(() => expect(screen.getByRole("button", { name: "预览 Markdown" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "预览 Markdown" }));
    await waitFor(() => expect(screen.getByText(/# 阶段报告/)).toBeTruthy());

    const downloadButton = screen.getByRole("button", {
      name: "下载 阶段报告 V1 Markdown",
    });
    fireEvent.click(downloadButton);
    await waitFor(() => expect(downloadButton).toHaveClass("ant-btn-loading"));
    fireEvent.click(downloadButton);

    expect(mocks.getReportMarkdown).toHaveBeenCalledTimes(2);

    resolveDownload(previewMarkdown);
    await waitFor(() => expect(mocks.downloadMarkdown).toHaveBeenCalledTimes(1));
  });
});

describe("ReportPanel report request feedback", () => {
  const requested = {
    report_request_id: "request-1",
    session_id: "session-1",
    report_type: "STAGE" as const,
    status: "QUEUED",
    error_code: null,
    requested_after_input_seq: 0,
    created_at: "2026-12-01T01:05:00Z",
  };

  beforeEach(() => {
    mocks.listReports.mockReset();
    mocks.getReportMarkdown.mockReset();
    mocks.requestReport.mockReset();
    mocks.getReportRequest.mockReset();
    mocks.listReports.mockResolvedValue([]);
    mocks.requestReport.mockResolvedValue(requested);
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("shows the error code when the report request fails", async () => {
    const errorSpy = vi.spyOn(message, "error").mockImplementation(() => undefined as never);
    mocks.getReportRequest.mockResolvedValue({
      ...requested,
      status: "FAILED",
      error_code: "InvalidStateTransition",
    });

    renderPanel();
    await waitFor(() => expect(screen.getByRole("button", { name: "阶段报告" })).toBeTruthy());
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("button", { name: "阶段报告" }));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1600);
    });

    expect(errorSpy).toHaveBeenCalledWith(
      expect.stringContaining("InvalidStateTransition"),
    );
  });

  it("warns when the report is still generating after the poll window", async () => {
    const warningSpy = vi
      .spyOn(message, "warning")
      .mockImplementation(() => undefined as never);
    mocks.getReportRequest.mockResolvedValue({ ...requested, status: "QUEUED" });

    renderPanel();
    await waitFor(() => expect(screen.getByRole("button", { name: "阶段报告" })).toBeTruthy());
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("button", { name: "阶段报告" }));

    for (let index = 0; index < 9; index += 1) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1600);
      });
    }

    expect(warningSpy).toHaveBeenCalledWith("报告仍在生成，请稍后刷新");
  });
});
