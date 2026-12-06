import { useQuery } from "@tanstack/react-query";
import { Button, Descriptions, Drawer, List, Space, Tabs, Typography } from "antd";
import { api } from "../../shared/api/client";
import { dimensionLabel } from "../../shared/labels";
import { formatScope } from "../../shared/formatScope";
import { AuthorityStatusBadge, PriorityBadge, StatusBadge, TypeBadge } from "../../shared/components/Badges";
import { ErrorState, Loading } from "../../shared/components/StateViews";
import { queryKeys } from "../../app/queryClient";

export function RequirementDetailDrawer({
  requirementId,
  onClose,
  onLocateSource,
}: {
  requirementId: string | null;
  onClose: () => void;
  onLocateSource: (messageId: string) => void;
}) {
  const detailQuery = useQuery({
    queryKey: queryKeys.requirement(requirementId ?? "none"),
    queryFn: () => api.getRequirement(requirementId as string),
    enabled: Boolean(requirementId),
  });
  const detail = detailQuery.data;

  return (
    <Drawer
      title={detail ? `${detail.display_no} · ${detail.title}` : "需求详情"}
      width={720}
      open={Boolean(requirementId)}
      onClose={onClose}
      destroyOnHidden
    >
      {detailQuery.isLoading ? <Loading /> : null}
      {detailQuery.isError ? <ErrorState message={(detailQuery.error as Error).message} /> : null}
      {detail ? (
        <Space direction="vertical" style={{ width: "100%" }} size="middle">
          <div className="badge-row">
            <TypeBadge type={detail.requirement_type} />
            <StatusBadge status={detail.status} />
            <AuthorityStatusBadge status={detail.authority_status} />
            <PriorityBadge priority={detail.priority} priorityStatus={detail.priority_status} />
          </div>
          <Typography.Text type="secondary">
            维度：{dimensionLabel(detail.dimension_code)} · 约束：
            {detail.constraint_type === "HARD" ? "硬约束" : detail.constraint_type === "SOFT" ? "软偏好" : "未判断"} ·
            当前版本 V{detail.version_no}
          </Typography.Text>
          <Typography.Text type="secondary">
            字段、证据、版本、状态历史与制度核验均为只读；确认/编辑请通过对话完成。
          </Typography.Text>

          <Tabs
            items={[
              {
                key: "fields",
                label: "结构化字段",
                children: (
                  <Descriptions column={1} size="small" bordered>
                    {detail.fields.map((field) => (
                      <Descriptions.Item
                        key={field.field_code}
                        label={`${field.label_zh ?? field.field_code}${field.critical ? "（关键）" : ""}`}
                      >
                        {field.display_value ??
                          String(field.normalized_value ?? field.raw_value ?? field.field_status)}
                        {field.display_value || !field.unit_code ? "" : ` ${field.unit_code}`}
                        <TagStatus status={field.field_status} />
                        <div className="meta-text">范围：{formatScope(field.scope)}</div>
                      </Descriptions.Item>
                    ))}
                  </Descriptions>
                ),
              },
              {
                key: "evidence",
                label: "证据链",
                children: (
                  <List
                    size="small"
                    dataSource={detail.evidences}
                    locale={{ emptyText: "无证据" }}
                    renderItem={(evidence) => (
                      <List.Item
                        actions={
                          evidence.source_message_id
                            ? [
                                <Button
                                  key="locate"
                                  type="link"
                                  onClick={() => onLocateSource(evidence.source_message_id as string)}
                                >
                                  定位来源消息
                                </Button>,
                              ]
                            : []
                        }
                      >
                        <Space direction="vertical" size={0}>
                          <Typography.Text>{evidence.evidence_type}</Typography.Text>
                          {evidence.quote_redacted ? (
                            <Typography.Text code>“{evidence.quote_redacted}”</Typography.Text>
                          ) : null}
                          <span className="meta-text">
                            区间 {evidence.source_start_utf16 ?? "-"} - {evidence.source_end_utf16 ?? "-"}
                          </span>
                        </Space>
                      </List.Item>
                    )}
                  />
                ),
              },
              {
                key: "versions",
                label: "版本历史",
                children: (
                  <List
                    size="small"
                    dataSource={detail.versions}
                    renderItem={(version) => (
                      <List.Item>
                        <Space direction="vertical" size={0}>
                          <Typography.Text strong>
                            V{version.version_no} · {version.title}
                          </Typography.Text>
                          <span className="meta-text">
                            {version.change_type} · {version.change_reason ?? "—"} ·{" "}
                            {version.created_at
                              ? new Date(version.created_at).toLocaleString("zh-CN")
                              : ""}
                          </span>
                          <span className="meta-text">
                            优先级：{version.priority ?? "未设置"}（
                            {version.priority_status === "AI_SUGGESTED" ? "AI 建议，未确认" : version.priority_status}）
                          </span>
                        </Space>
                      </List.Item>
                    )}
                  />
                ),
              },
              {
                key: "history",
                label: "状态与确认",
                children: (
                  <List
                    size="small"
                    dataSource={detail.status_history}
                    header={<Typography.Text type="secondary">状态变更历史</Typography.Text>}
                    renderItem={(row) => (
                      <List.Item>
                        <span className="meta-text">
                          {String(row.from_status ?? "—")} → {String(row.to_status)}（
                          {String(row.reason_code)}）
                        </span>
                      </List.Item>
                    )}
                  />
                ),
              },
              {
                key: "authority",
                label: "制度核验",
                children: (
                  <List
                    size="small"
                    dataSource={detail.authority_verifications}
                    locale={{ emptyText: "尚无制度核验记录" }}
                    renderItem={(row) => (
                      <List.Item>
                        <span className="meta-text">
                          {String(row.verification_result)} · {String(row.verifier_role)} ·{" "}
                          {JSON.stringify(row.source_reference)}
                        </span>
                      </List.Item>
                    )}
                  />
                ),
              },
            ]}
          />
        </Space>
      ) : null}
    </Drawer>
  );
}

function TagStatus({ status }: { status: string }) {
  return <span className="meta-text">（{status}）</span>;
}
