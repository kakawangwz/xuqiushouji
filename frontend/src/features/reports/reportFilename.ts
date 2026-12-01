import type { ReportType } from "../../shared/api/types";

export const REPORT_TYPE_FILE_LABELS: Record<ReportType, string> = {
  STAGE: "阶段报告",
  FINAL: "最终报告",
  CHANGE: "变更报告",
};

const ILLEGAL_FILENAME_CHARS = /[\\/:*?"<>|]/g;
const MAX_TITLE_CHARS = 80;

function stripControlCharacters(value: string): string {
  return Array.from(value)
    .map((char) => (char.charCodeAt(0) < 0x20 ? "_" : char))
    .join("");
}

function sanitizeTitle(title: string): string {
  const normalized = title.normalize("NFC").replace(/\s+/g, " ").trim();
  const sanitized = stripControlCharacters(normalized)
    .replace(ILLEGAL_FILENAME_CHARS, "_")
    .replace(/_+/g, "_")
    .replace(/^[.\s_]+|[.\s_]+$/g, "")
    .trim();
  const bounded = Array.from(sanitized).slice(0, MAX_TITLE_CHARS).join("");
  return bounded.replace(/[.\s_]+$/g, "").trim();
}

function formatTimestamp(value: Date): string {
  const pad = (part: number) => String(part).padStart(2, "0");
  return (
    `${value.getFullYear()}${pad(value.getMonth() + 1)}${pad(value.getDate())}` +
    `-${pad(value.getHours())}${pad(value.getMinutes())}`
  );
}

export function buildReportFilename({
  sessionTitle,
  reportType,
  reportVersion,
  generatedAt,
  reportId,
}: {
  sessionTitle: string;
  reportType: ReportType;
  reportVersion: number;
  generatedAt: Date;
  reportId: string;
}): string {
  const title = sanitizeTitle(sessionTitle) || `report-${reportId}`;
  const typeLabel = REPORT_TYPE_FILE_LABELS[reportType] ?? reportType;
  return `${title}_${typeLabel}_V${reportVersion}_${formatTimestamp(generatedAt)}.md`;
}
