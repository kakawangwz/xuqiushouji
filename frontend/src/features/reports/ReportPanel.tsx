import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Descriptions, List, Modal, Space, Tag, Typography, message } from "antd";
import { api } from "../../shared/api/client";
import type { ReportType } from "../../shared/api/types";
import { queryKeys } from "../../app/queryClient";
import { buildReportFilename, REPORT_TYPE_FILE_LABELS } from "./reportFilename";
import { downloadMarkdown } from "./download";

export function ReportPanel({
  sessionId,
  sessionTitle,
}: {
  sessionId: string;
  sessionTitle: string;
}) {
  const queryClient = useQueryClient();
  const [previewId, setPreviewId] = useState<string | null>(null);
  const [finalOpen, setFinalOpen] = useState(false);
  const [downloading, setDownloading] = useState(false);
  // Report creation is only mounted by the local/test harness; production is chat-only.
  const canGenerate = import.meta.env.MODE !== "production";

  const reportsQuery = useQuery({
    queryKey: queryKeys.reports(sessionId),
    queryFn: () => api.listReports(sessionId),
  });
  const markdownQuery = useQuery({
    queryKey: queryKeys.reportMarkdown(previewId ?? "none"),
    queryFn: () => api.getReportMarkdown(previewId as string),
    enabled: Boolean(previewId),
  });

  const previewReport = reportsQuery.data?.find((report) => report.report_id === previewId);

  const handleDownload = async () => {
    if (!previewReport || downloading) return;
    setDownloading(true);
    try {
      // Always fetch fresh so this download writes its own report.exported audit.
      const markdown = await api.getReportMarkdown(previewReport.report_id);
      downloadMarkdown({
        filename: buildReportFilename({
          sessionTitle,
          reportType: previewReport.report_type,
          reportVersion: previewReport.report_version,
          generatedAt: new Date(previewReport.generated_at),
          reportId: previewReport.report_id,
        }),
        content: markdown.content_md,
      });
    } catch (error) {
      message.error((error as Error).message);
    } finally {
      setDownloading(false);
    }
  };

  const requestMutation = useMutation({
    mutationFn: (reportType: ReportType) =>
      api.requestReport(sessionId, { report_type: reportType }),
    onSuccess: async (request) => {
      message.info("报告生成请求已提交，正在生成…");
      let lastStatus = "QUEUED";
      let errorCode: string | null = null;
      for (let attempt = 0; attempt < 8; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 1500));
        try {
          const status = await api.getReportRequest(request.report_request_id);
          lastStatus = status.status;
          errorCode = status.error_code;
          if (status.status === "SUCCEEDED" || status.status === "FAILED") break;
        } catch (error) {
          message.error((error as Error).message);
          lastStatus = "ERROR";
          break;
        }
      }
      if (lastStatus === "SUCCEEDED") {
        message.success("报告已生成");
      } else if (lastStatus === "FAILED") {
        message.error(`报告生成失败${errorCode ? `：${errorCode}` : ""}`);
      } else if (lastStatus !== "ERROR") {
        message.warning("报告仍在生成，请稍后刷新");
      }
      void queryClient.invalidateQueries({ queryKey: queryKeys.reports(sessionId) });
    },
    onError: (error: Error) => message.error(error.message),
  });

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      {canGenerate ? (
        <Card size="small" title="生成报告（基于不可变快照）">
          <Space wrap>
            <Button onClick={() => requestMutation.mutate("STAGE")} loading={requestMutation.isPending}>
              阶段报告
            </Button>
            <Button onClick={() => setFinalOpen(true)} loading={requestMutation.isPending}>
              最终报告
            </Button>
            <Button onClick={() => requestMutation.mutate("CHANGE")} loading={requestMutation.isPending}>
              变更报告
            </Button>
            <Button onClick={() => void reportsQuery.refetch()} loading={reportsQuery.isFetching}>
              刷新列表
            </Button>
          </Space>
          <Typography.Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0 }}>
            报告生成后内容固定；“报告已生成”不等于“需求收集已完成”，未决事项会单列。
          </Typography.Paragraph>
        </Card>
      ) : null}

      <List
        dataSource={reportsQuery.data ?? []}
        locale={{ emptyText: "暂无报告" }}
        renderItem={(report) => (
          <Card size="small" style={{ marginBottom: 8 }}>
            <Descriptions size="small" column={1}>
              <Descriptions.Item label="版本">
                {report.report_type} V{report.report_version}
              </Descriptions.Item>
              <Descriptions.Item label="快照版本">{report.snapshot_revision}</Descriptions.Item>
              <Descriptions.Item label="生成时间">
                {new Date(report.generated_at).toLocaleString("zh-CN")}
              </Descriptions.Item>
              <Descriptions.Item label="未决事项">
                {report.unresolved_total}
                {report.collection_complete ? (
                  <Tag color="green" style={{ marginLeft: 8 }}>
                    收集已完成
                  </Tag>
                ) : (
                  <Tag color="orange" style={{ marginLeft: 8 }}>
                    收集未完成
                  </Tag>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="Content Hash">
                <Typography.Text code copyable>
                  {report.content_hash.slice(0, 16)}…
                </Typography.Text>
              </Descriptions.Item>
            </Descriptions>
            <Button size="small" onClick={() => setPreviewId(report.report_id)}>
              预览 Markdown
            </Button>
          </Card>
        )}
      />

      <Modal
        title="生成最终报告"
        open={finalOpen}
        onCancel={() => setFinalOpen(false)}
        onOk={() => {
          setFinalOpen(false);
          requestMutation.mutate("FINAL");
        }}
        okText="生成最终报告"
        cancelText="取消"
      >
        <Alert
          type="warning"
          showIcon
          message="未决事项会保留"
          description="若仍有未决冲突或待跟进事项，报告会按当前快照生成并单列这些事项；生成报告不等于需求收集已完成。"
        />
      </Modal>

      <Modal
        title="报告预览"
        open={Boolean(previewId)}
        onCancel={() => setPreviewId(null)}
        footer={[
          <Button
            key="download"
            type="primary"
            onClick={handleDownload}
            loading={downloading}
            disabled={!previewReport}
            aria-label={
              previewReport
                ? `下载 ${REPORT_TYPE_FILE_LABELS[previewReport.report_type] ?? previewReport.report_type} V${previewReport.report_version} Markdown`
                : "下载 Markdown"
            }
          >
            下载 Markdown
          </Button>,
          <Button
            key="copy"
            onClick={async () => {
              await navigator.clipboard.writeText(markdownQuery.data?.content_md ?? "");
              message.success("Markdown 已复制");
            }}
          >
            复制 Markdown
          </Button>,
          <Button key="close" onClick={() => setPreviewId(null)}>
            关闭
          </Button>,
        ]}
        width={900}
      >
        {markdownQuery.data ? (
          <pre
            style={{
              maxHeight: "60vh",
              overflow: "auto",
              background: "#fafafa",
              padding: 12,
              whiteSpace: "pre-wrap",
            }}
          >
            {markdownQuery.data.content_md}
          </pre>
        ) : (
          <Alert type="info" message="加载中…" />
        )}
      </Modal>
    </Space>
  );
}
