import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  List,
  Modal,
  Select,
  Space,
  Tabs,
  Typography,
  message,
} from "antd";
import type { FormInstance } from "antd";
import { api, ApiError } from "../../shared/api/client";
import type { RequirementDetail as RequirementDetailType } from "../../shared/api/types";
import { AUTHORITY_LABELS, STATUS_LABELS, dimensionLabel } from "../../shared/labels";
import { formatScope } from "../../shared/formatScope";
import { AuthorityStatusBadge, PriorityBadge, StatusBadge, TypeBadge } from "../../shared/components/Badges";
import { ErrorState, Loading } from "../../shared/components/StateViews";
import { useAuth } from "../../shared/auth/AuthProvider";
import { queryKeys } from "../../app/queryClient";

type ActionKind = "edit" | "confirm" | "withdraw" | "status" | "verify" | null;

export function RequirementDetailDrawer({
  requirementId,
  onClose,
  onLocateSource,
}: {
  requirementId: string | null;
  onClose: () => void;
  onLocateSource: (messageId: string) => void;
}) {
  const queryClient = useQueryClient();
  const { hasRole } = useAuth();
  const [action, setAction] = useState<ActionKind>(null);
  const [form] = Form.useForm();

  const detailQuery = useQuery({
    queryKey: queryKeys.requirement(requirementId ?? "none"),
    queryFn: () => api.getRequirement(requirementId as string),
    enabled: Boolean(requirementId),
  });
  const detail = detailQuery.data;

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["requirements"] });
    void queryClient.invalidateQueries({ queryKey: ["requirement"] });
    void queryClient.invalidateQueries({ queryKey: ["versions"] });
  };

  const handleError = (error: Error) => {
    if (error instanceof ApiError && error.code === "VERSION_CONFLICT") {
      message.error("版本已变化（409），请重新加载后再操作，避免覆盖他人修改");
      void detailQuery.refetch();
      return;
    }
    message.error(error.message);
  };

  const confirmMutation = useMutation({
    mutationFn: (note?: string) =>
      api.confirmRequirement(detail!.requirement_id, detail!.version_no, note),
    onSuccess: () => {
      message.success("需求已确认；制度核验状态未被改变");
      setAction(null);
      invalidate();
    },
    onError: handleError,
  });

  const withdrawMutation = useMutation({
    mutationFn: (reason: string) =>
      api.withdrawRequirement(detail!.requirement_id, detail!.version_no, reason),
    onSuccess: () => {
      message.success("需求已撤回，历史与审计保留");
      setAction(null);
      invalidate();
    },
    onError: handleError,
  });

  const statusMutation = useMutation({
    mutationFn: (values: { target_status: string; reason: string }) =>
      api.statusCommand(detail!.requirement_id, detail!.version_no, values.target_status, values.reason),
    onSuccess: () => {
      message.success("状态已更新");
      setAction(null);
      invalidate();
    },
    onError: handleError,
  });

  const editMutation = useMutation({
    mutationFn: (values: { title: string; description: string }) =>
      api.patchRequirement(detail!.requirement_id, {
        expected_version: detail!.version_no,
        title: values.title,
        description: values.description,
        change_reason: "用户在需求详情中编辑",
      }),
    onSuccess: () => {
      message.success("已生成新版本");
      setAction(null);
      invalidate();
    },
    onError: handleError,
  });

  const verifyMutation = useMutation({
    mutationFn: (values: {
      title: string;
      document_no: string;
      version: string;
      clause?: string;
      url?: string;
      verification_result: "SOURCE_PROVIDED" | "AUTHORIZED_VERIFIED";
      note?: string;
    }) =>
      api.verifyAuthority(detail!.requirement_id, {
        version_no: detail!.version_no,
        source_reference: {
          title: values.title,
          document_no: values.document_no,
          version: values.version,
          clause: values.clause,
          url: values.url,
        },
        verification_result: values.verification_result,
        note: values.note,
      }),
    onSuccess: () => {
      message.success("制度核验已记录");
      setAction(null);
      invalidate();
    },
    onError: handleError,
  });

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

          <Space wrap>
            <Button type="primary" onClick={() => setAction("confirm")} disabled={detail.status !== "TO_CONFIRM"}>
              确认该版本
            </Button>
            <Button onClick={() => setAction("edit")}>编辑</Button>
            <Button onClick={() => setAction("status")} danger={false}>
              跳过 / 延后 / 不适用 / 转待澄清 / 转待跟进
            </Button>
            <Button danger onClick={() => setAction("withdraw")}>
              撤回
            </Button>
            {hasRole("POLICY_VERIFIER") ? (
              <Button onClick={() => setAction("verify")}>制度核验（仅核验人）</Button>
            ) : null}
          </Space>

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
                          String(
                            field.normalized_value ??
                              field.raw_value ??
                              field.field_status,
                          )}
                        {field.display_value || !field.unit_code
                          ? ""
                          : ` ${field.unit_code}`}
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

      <ActionModal
        action={action}
        detail={detail ?? null}
        form={form}
        onCancel={() => setAction(null)}
        onSubmit={(kind, values) => {
          if (kind === "confirm") {
            confirmMutation.mutate(values.note);
          } else if (kind === "withdraw") {
            if (!values.reason) return;
            withdrawMutation.mutate(values.reason);
          } else if (kind === "status") {
            if (!values.target_status || !values.reason) return;
            statusMutation.mutate({
              target_status: values.target_status,
              reason: values.reason,
            });
          } else if (kind === "edit") {
            if (!values.title) return;
            editMutation.mutate({
              title: values.title,
              description: values.description ?? "",
            });
          } else if (kind === "verify") {
            if (
              !values.title ||
              !values.document_no ||
              !values.version ||
              !values.verification_result
            ) {
              return;
            }
            verifyMutation.mutate({
              title: values.title,
              document_no: values.document_no,
              version: values.version,
              clause: values.clause,
              url: values.url,
              verification_result: values.verification_result,
              note: values.note,
            });
          }
        }}
      />
    </Drawer>
  );
}

function TagStatus({ status }: { status: string }) {
  return <span className="meta-text">（{status}）</span>;
}

interface ActionValues {
  reason?: string;
  note?: string;
  target_status?: string;
  title?: string;
  description?: string;
  document_no?: string;
  version?: string;
  clause?: string;
  url?: string;
  verification_result?: "SOURCE_PROVIDED" | "AUTHORIZED_VERIFIED";
}

function ActionModal({
  action,
  detail,
  form,
  onCancel,
  onSubmit,
}: {
  action: ActionKind;
  detail: RequirementDetailType | null;
  form: FormInstance<ActionValues>;
  onCancel: () => void;
  onSubmit: (kind: NonNullable<ActionKind>, values: ActionValues) => void;
}) {
  if (!action || !detail) return null;
  const titles: Record<NonNullable<ActionKind>, string> = {
    edit: "编辑需求（生成新版本）",
    confirm: "确认需求版本",
    withdraw: "撤回需求",
    status: "需求状态命令",
    verify: "记录制度核验（文本引用）",
  };
  return (
    <Modal
      title={titles[action]}
      open
      onCancel={onCancel}
      onOk={() => form.submit()}
      okText="提交"
      cancelText="取消"
      destroyOnHidden
    >
      <Form<ActionValues>
        form={form}
        layout="vertical"
        onFinish={(values) => onSubmit(action, values)}
        initialValues={{
          title: detail.title,
          description: detail.description,
          version: detail.version_no ? String(detail.version_no) : "",
        }}
      >
        {action === "confirm" ? (
          <>
            <Typography.Paragraph>
              确认绑定 <strong>当前版本 V{detail.version_no}</strong>。确认不会改变制度核验状态。
            </Typography.Paragraph>
            <Form.Item name="note" label="确认备注">
              <Input.TextArea rows={2} maxLength={1000} />
            </Form.Item>
          </>
        ) : null}
        {action === "withdraw" ? (
          <Form.Item name="reason" label="撤回原因" rules={[{ required: true, message: "请填写原因" }]}>
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        ) : null}
        {action === "status" ? (
          <>
            <Form.Item
              name="target_status"
              label="目标状态"
              rules={[{ required: true, message: "请选择目标状态" }]}
            >
              <Select
                options={[
                  { value: "DEFERRED", label: STATUS_LABELS.DEFERRED },
                  { value: "SKIPPED", label: STATUS_LABELS.SKIPPED },
                  { value: "NOT_APPLICABLE", label: STATUS_LABELS.NOT_APPLICABLE },
                  { value: "TO_CLARIFY", label: STATUS_LABELS.TO_CLARIFY },
                  { value: "FOLLOW_UP", label: STATUS_LABELS.FOLLOW_UP },
                ]}
              />
            </Form.Item>
            <Form.Item name="reason" label="原因（必填）" rules={[{ required: true, message: "请填写原因" }]}>
              <Input.TextArea rows={2} maxLength={500} />
            </Form.Item>
          </>
        ) : null}
        {action === "edit" ? (
          <>
            <Form.Item name="title" label="标题" rules={[{ required: true }]}>
              <Input maxLength={300} />
            </Form.Item>
            <Form.Item name="description" label="描述">
              <Input.TextArea rows={4} maxLength={20000} />
            </Form.Item>
          </>
        ) : null}
        {action === "verify" ? (
          <>
            <Form.Item name="title" label="制度名称" rules={[{ required: true }]}>
              <Input maxLength={300} />
            </Form.Item>
            <Form.Item name="document_no" label="文号" rules={[{ required: true }]}>
              <Input maxLength={120} />
            </Form.Item>
            <Form.Item name="version" label="版本" rules={[{ required: true }]}>
              <Input maxLength={60} />
            </Form.Item>
            <Form.Item name="clause" label="条款">
              <Input maxLength={120} />
            </Form.Item>
            <Form.Item name="url" label="院内链接">
              <Input maxLength={500} />
            </Form.Item>
            <Form.Item name="verification_result" label="核验结论" rules={[{ required: true }]}>
              <Select
                options={[
                  { value: "SOURCE_PROVIDED", label: AUTHORITY_LABELS.SOURCE_PROVIDED },
                  { value: "AUTHORIZED_VERIFIED", label: AUTHORITY_LABELS.AUTHORIZED_VERIFIED },
                ]}
              />
            </Form.Item>
            <Form.Item name="note" label="备注">
              <Input.TextArea rows={2} maxLength={1000} />
            </Form.Item>
          </>
        ) : null}
      </Form>
    </Modal>
  );
}
