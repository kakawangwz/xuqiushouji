import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Card, Descriptions, Empty, Space, Table, Tag, Typography } from "antd";
import { api } from "../../shared/api/client";
import type { IntentAnalysisAttempt, IntentFieldDto } from "../../shared/api/types";
import {
  confidenceLabel,
  dimensionLabel,
  fieldStatusLabel,
  intentLabel,
} from "../../shared/labels";
import { ErrorState, Loading } from "../../shared/components/StateViews";
import { queryKeys } from "../../app/queryClient";

const PENDING_STATUSES = new Set(["RECEIVED", "QUEUED", "PROCESSING"]);

export function IntentPanel({
  messageId,
  processingStatus,
  isPinned = false,
  hasNewer = false,
  onReturnLatest,
  onLocateMessage,
}: {
  messageId: string | null;
  processingStatus?: string;
  isPinned?: boolean;
  hasNewer?: boolean;
  onReturnLatest?: () => void;
  onLocateMessage?: (messageId: string) => void;
}) {
  const query = useQuery({
    queryKey: queryKeys.analysis(messageId ?? "none"),
    queryFn: () => api.getAnalysis(messageId as string),
    enabled: Boolean(messageId),
  });

  if (!messageId) {
    return <Empty description="发送或选择一条用户消息，查看该轮意图理解" />;
  }
  if (query.isLoading) return <Loading tip="加载解析结果…" />;
  if (query.isError) return <ErrorState message={(query.error as Error).message} />;

  const current = query.data?.current ?? null;
  if (!current) {
    return (
      <Space direction="vertical" style={{ width: "100%" }}>
        {isPinned ? <PinnedAlert hasNewer={hasNewer} onReturnLatest={onReturnLatest} /> : null}
        <Empty
          description={
            processingStatus && PENDING_STATUSES.has(processingStatus)
              ? "该消息正在解析/排队中，请稍候"
              : "该消息尚无解析结果（可能仍在排队或已失败）"
          }
        />
      </Space>
    );
  }

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      {isPinned ? <PinnedAlert hasNewer={hasNewer} onReturnLatest={onReturnLatest} /> : null}

      <Card size="small" title="本轮意图理解">
        <Descriptions column={1} size="small">
          <Descriptions.Item label="主意图">
            {intentLabel(current.primary_intent)}
          </Descriptions.Item>
          <Descriptions.Item label="附加意图">
            {current.secondary_intents.length
              ? current.secondary_intents.map(intentLabel).join("、")
              : "—"}
          </Descriptions.Item>
          <Descriptions.Item label="涉及维度">
            {current.dimensions.length
              ? current.dimensions.map(dimensionLabel).join("、")
              : "—"}
          </Descriptions.Item>
          <Descriptions.Item label="分析状态">{current.analysis_status}</Descriptions.Item>
          <Descriptions.Item label="模型/Prompt">
            <span className="meta-text">
              {current.model_provider}/{current.model_name} · prompt {current.prompt_version} · 第{" "}
              {current.attempt_no} 次尝试
            </span>
          </Descriptions.Item>
        </Descriptions>
        {current.risk_flags.length ? (
          <Space wrap>
            {current.risk_flags.map((flag) => (
              <Tag color="volcano" key={flag}>
                {flag}
              </Tag>
            ))}
          </Space>
        ) : null}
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

      <FieldsCard current={current} onLocateMessage={onLocateMessage} />
    </Space>
  );
}

function PinnedAlert({
  hasNewer,
  onReturnLatest,
}: {
  hasNewer: boolean;
  onReturnLatest?: () => void;
}) {
  return (
    <Alert
      type={hasNewer ? "warning" : "info"}
      showIcon
      message={hasNewer ? "有新解析，正在查看历史解析" : "正在查看历史解析"}
      action={
        onReturnLatest ? (
          <Button size="small" onClick={onReturnLatest}>
            回到最新
          </Button>
        ) : null
      }
    />
  );
}

function FieldsCard({
  current,
  onLocateMessage,
}: {
  current: IntentAnalysisAttempt;
  onLocateMessage?: (messageId: string) => void;
}) {
  return (
    <Card size="small" title="抽取字段候选">
      <Table<IntentFieldDto>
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
                  {row.critical ? (
                    <Tag color="red" style={{ marginLeft: 4 }}>
                      关键
                    </Tag>
                  ) : null}
                </Typography.Text>
                <span className="meta-text">
                  {row.dimension_label || dimensionLabel(row.dimension_code)}
                </span>
              </Space>
            ),
          },
          {
            title: "值",
            render: (_, row) => <span>{row.display_value ?? row.raw_text}</span>,
          },
          {
            title: "置信",
            width: 72,
            render: (_, row) => confidenceLabel(row.confidence_level),
          },
          {
            title: "状态",
            width: 96,
            render: (_, row) => fieldStatusLabel(row.field_status),
          },
          {
            title: "来源",
            width: 72,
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
        ]}
      />
    </Card>
  );
}
