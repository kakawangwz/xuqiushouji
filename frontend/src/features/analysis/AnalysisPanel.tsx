import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Descriptions, Empty, Space, Table, Tag, Typography, message } from "antd";
import { api } from "../../shared/api/client";
import type { AnalysisField } from "../../shared/api/types";
import { dimensionLabel } from "../../shared/labels";
import { formatScope } from "../../shared/formatScope";
import { ErrorState, Loading } from "../../shared/components/StateViews";
import { FieldCorrectionForm } from "./FieldCorrectionForm";
import { queryKeys } from "../../app/queryClient";

const NEXT_ACTION_LABELS: Record<string, string> = {
  CLARIFY_FIELD: "需要澄清字段",
  CONFIRM_REQUIREMENT: "等待用户确认",
  SUGGEST_CONFIRMATION: "建议确认（需用户点击确认）",
  CONTINUE_DIALOGUE: "继续对话",
  REDIRECT_TO_SCOPE: "引导回排班话题",
  EXPLAIN_BOUNDARY: "说明本期边界",
  REFUSE_AND_REDIRECT: "拒绝并引导",
};

export function AnalysisPanel({
  messageId,
  onLocateMessage,
  isPinned = false,
  hasNewer = false,
  onReturnLatest,
}: {
  messageId: string | null;
  onLocateMessage?: (messageId: string) => void;
  isPinned?: boolean;
  hasNewer?: boolean;
  onReturnLatest?: () => void;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<AnalysisField | null>(null);
  const query = useQuery({
    queryKey: queryKeys.analysis(messageId ?? "none"),
    queryFn: () => api.getAnalysis(messageId as string),
    enabled: Boolean(messageId),
  });
  const feedback = useMutation({
    mutationFn: (input: { analysisId: string; type: string }) =>
      api.analysisFeedback(input.analysisId, input.type),
    onSuccess: () => message.success("反馈已记录（不改变需求确认状态）"),
    onError: (error: Error) => message.error(error.message),
  });

  if (!messageId) {
    return <Empty description="选择右侧消息或左侧需求卡，查看该轮解析" />;
  }
  if (query.isLoading) return <Loading />;
  if (query.isError) return <ErrorState message={(query.error as Error).message} />;
  const current = query.data?.current;
  if (!current) {
    return <Empty description="该消息尚无解析结果（可能仍在排队或已失败）" />;
  }

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      {isPinned ? (
        <Alert
          type={hasNewer ? "warning" : "info"}
          showIcon
          message="正在查看历史解析"
          description={hasNewer ? "有新解析，回到最新" : undefined}
          action={
            onReturnLatest ? (
              <Button size="small" onClick={onReturnLatest}>
                回到最新
              </Button>
            ) : null
          }
        />
      ) : hasNewer ? (
        <Alert
          type="warning"
          showIcon
          message="有新解析，回到最新"
          action={
            onReturnLatest ? (
              <Button size="small" onClick={onReturnLatest}>
                回到最新
              </Button>
            ) : null
          }
        />
      ) : null}

      <Card size="small" title="本轮意图理解">
        <Descriptions column={1} size="small">
          <Descriptions.Item label="主意图">{current.primary_intent ?? "—"}</Descriptions.Item>
          <Descriptions.Item label="附加意图">
            {current.secondary_intents.length ? current.secondary_intents.join("、") : "—"}
          </Descriptions.Item>
          <Descriptions.Item label="操作类型">
            {current.operation_types.length ? current.operation_types.join("、") : "—"}
          </Descriptions.Item>
          <Descriptions.Item label="涉及维度">
            {current.dimensions.length ? current.dimensions.map(dimensionLabel).join("、") : "—"}
          </Descriptions.Item>
          <Descriptions.Item label="关联需求">
            {current.related_requirement_display_nos.length
              ? current.related_requirement_display_nos.join("、")
              : "—"}
          </Descriptions.Item>
          <Descriptions.Item label="下一步动作">
            {current.next_action ? NEXT_ACTION_LABELS[current.next_action] ?? current.next_action : "—"}
          </Descriptions.Item>
          <Descriptions.Item label="模型/Prompt">
            <span className="meta-text">
              {current.model_provider}/{current.model_name} · prompt {current.prompt_version} · 第{" "}
              {current.attempt_no} 次尝试
            </span>
          </Descriptions.Item>
        </Descriptions>
        <Space wrap>
          <Button size="small" onClick={() => feedback.mutate({ analysisId: current.analysis_id, type: "MARKED_CORRECT" })}>
            标记正确
          </Button>
          <Button size="small" onClick={() => feedback.mutate({ analysisId: current.analysis_id, type: "IGNORED" })}>
            忽略
          </Button>
          <Button size="small" onClick={() => feedback.mutate({ analysisId: current.analysis_id, type: "NEEDS_REVIEW" })}>
            需要复核
          </Button>
        </Space>
      </Card>

      {current.ambiguities.length ? (
        <Alert
          type="warning"
          showIcon
          message="存在歧义，相关字段不会被自动确认"
          description={
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {current.ambiguities.map((item, index) => (
                <li key={`${item.field_code}-${index}`}>
                  {dimensionLabel(item.dimension_code)} / {item.field_code}：{item.reason}
                </li>
              ))}
            </ul>
          }
        />
      ) : null}

      {current.risk_flags.length ? (
        <Space wrap>
          {current.risk_flags.map((flag) => (
            <Tag color="volcano" key={flag}>
              {flag}
            </Tag>
          ))}
        </Space>
      ) : null}

      <Card size="small" title="抽取字段候选">
        <Table<AnalysisField>
          size="small"
          rowKey="extracted_field_id"
          pagination={false}
          dataSource={current.fields}
          locale={{ emptyText: "本轮没有抽取到字段" }}
          columns={[
            {
              title: "字段",
              render: (_, row) => (
                <Space direction="vertical" size={0}>
                  <Typography.Text>
                    {row.label_zh ?? row.field_code}
                    {row.critical ? <Tag color="red" style={{ marginLeft: 4 }}>关键</Tag> : null}
                  </Typography.Text>
                  <span className="meta-text">{dimensionLabel(row.dimension_code)}</span>
                </Space>
              ),
            },
            {
              title: "值",
              render: (_, row) => {
                const value =
                  row.display_value ??
                  row.normalized_value ??
                  row.raw_value ??
                  row.raw_text;
                if (value === null || value === undefined || value === "") {
                  return <span className="meta-text">{row.field_status}</span>;
                }
                const suffix = row.display_value || !row.unit_code ? "" : ` ${row.unit_code}`;
                return (
                  <span>
                    {String(value)}
                    {suffix}
                  </span>
                );
              },
            },
            {
              title: "范围",
              render: (_, row) => (
                <span className="meta-text">{formatScope(row.scope)}</span>
              ),
              width: 150,
            },
            { title: "置信", dataIndex: "confidence_level", width: 72 },
            { title: "状态", dataIndex: "field_status", width: 96 },
            {
              title: "来源",
              render: (_, row) => (
                <Button
                  size="small"
                  type="link"
                  onClick={() => onLocateMessage?.(current.message_id)}
                  title={`${row.source_start_utf16}-${row.source_end_utf16}`}
                >
                  定位
                </Button>
              ),
            },
            {
              title: "纠正",
              render: (_, row) => (
                <Button size="small" onClick={() => setEditing(row)}>
                  纠正
                </Button>
              ),
            },
          ]}
        />
      </Card>

      <FieldCorrectionForm
        analysisId={current.analysis_id}
        field={editing}
        onClose={() => {
          setEditing(null);
          void queryClient.invalidateQueries({ queryKey: ["analysis"] });
        }}
      />
    </Space>
  );
}
