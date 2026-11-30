import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Alert, Button, Card, Descriptions, Form, Input, Layout, Select, Space, Typography, message } from "antd";
import { useNavigate } from "react-router-dom";
import { api } from "../../shared/api/client";
import type { DeletionRequestDto } from "../../shared/api/types";
import { useAuth } from "../../shared/auth/AuthProvider";

export function DeletionRequestsPage() {
  const { me, hasRole } = useAuth();
  const navigate = useNavigate();
  const [request, setRequest] = useState<DeletionRequestDto | null>(null);
  const [lookupId, setLookupId] = useState("");

  const createMutation = useMutation({
    mutationFn: (values: {
      resource_type: string;
      resource_ids: string;
      reason: string;
      legal_basis: string;
      retention_policy_version: string;
    }) =>
      api.createDeletion({
        resource_type: values.resource_type,
        resource_ids: values.resource_ids.split(/[,\s]+/).filter(Boolean),
        reason: values.reason,
        legal_basis: values.legal_basis,
        retention_policy_version: values.retention_policy_version,
      }),
    onSuccess: (created) => {
      setRequest(created);
      message.success("删除请求已创建，等待另一名平台管理员审批");
    },
    onError: (error: Error) => message.error(error.message),
  });

  const actionMutation = useMutation({
    mutationFn: (input: { kind: "approve" | "reject" | "execute"; note?: string }) => {
      if (!request) throw new Error("no request");
      if (input.kind === "approve") return api.approveDeletion(request.request_id, input.note ?? "同意");
      if (input.kind === "reject") return api.rejectDeletion(request.request_id, input.note ?? "依据不足");
      return api.executeDeletion(request.request_id);
    },
    onSuccess: (updated) => {
      setRequest(updated);
      message.success("状态已更新");
    },
    onError: (error: Error) => message.error(error.message),
  });

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Layout.Header style={{ background: "#fff", borderBottom: "1px solid #f0f0f0" }}>
        <Space style={{ height: "100%" }}>
          <Button onClick={() => navigate("/sessions")}>返回会话列表</Button>
          <Typography.Title level={5} style={{ margin: 0 }}>
            受控删除（FR-042）
          </Typography.Title>
        </Space>
      </Layout.Header>
      <Layout.Content style={{ maxWidth: 900, width: "100%", margin: "0 auto", padding: 20 }}>
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="只允许清理消息正文/报告内容；证据、确认、审计与撤回需求永不物理删除。默认不自动清理。"
        />
        <Card title="创建删除请求（TENANT_ADMIN / PLATFORM_ADMIN）" style={{ marginBottom: 16 }}>
          <Form
            layout="vertical"
            initialValues={{ resource_type: "MESSAGE_CONTENT", retention_policy_version: "1.0" }}
            onFinish={(values) => createMutation.mutate(values)}
          >
            <Form.Item name="resource_type" label="资源类型" rules={[{ required: true }]}>
              <Select
                options={[
                  { value: "MESSAGE_CONTENT", label: "消息正文" },
                  { value: "REPORT_CONTENT", label: "报告内容" },
                  { value: "SESSION_CONTENT", label: "会话内容（消息与报告）" },
                ]}
              />
            </Form.Item>
            <Form.Item name="resource_ids" label="资源 ID（逗号分隔）" rules={[{ required: true }]}>
              <Input />
            </Form.Item>
            <Form.Item name="reason" label="原因" rules={[{ required: true }]}>
              <Input.TextArea rows={2} maxLength={1000} />
            </Form.Item>
            <Form.Item name="legal_basis" label="书面依据" rules={[{ required: true }]}>
              <Input maxLength={500} />
            </Form.Item>
            <Form.Item name="retention_policy_version" label="留存策略版本" rules={[{ required: true }]}>
              <Input maxLength={32} />
            </Form.Item>
            <Button type="primary" htmlType="submit" loading={createMutation.isPending}>
              提交请求
            </Button>
          </Form>
        </Card>

        <Card title="查询请求" style={{ marginBottom: 16 }}>
          <Space.Compact style={{ width: "100%" }}>
            <Input value={lookupId} onChange={(event) => setLookupId(event.target.value)} placeholder="请求 ID" />
            <Button
              onClick={async () => {
                try {
                  setRequest(await api.getDeletion(lookupId.trim()));
                } catch (error) {
                  message.error((error as Error).message);
                }
              }}
            >
              查询
            </Button>
          </Space.Compact>
        </Card>

        {request ? (
          <Card title="请求详情">
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="请求 ID">{request.request_id}</Descriptions.Item>
              <Descriptions.Item label="状态">{request.status}</Descriptions.Item>
              <Descriptions.Item label="资源类型">{request.resource_type}</Descriptions.Item>
              <Descriptions.Item label="申请人">{request.requested_by}</Descriptions.Item>
              <Descriptions.Item label="审批人">{request.approved_by ?? "—"}</Descriptions.Item>
              <Descriptions.Item label="执行人">{request.executed_by ?? "—"}</Descriptions.Item>
              <Descriptions.Item label="结果">{JSON.stringify(request.result ?? {})}</Descriptions.Item>
            </Descriptions>
            <Space style={{ marginTop: 12 }} wrap>
              <Button
                disabled={!hasRole("PLATFORM_ADMIN") || request.status !== "PENDING_APPROVAL"}
                onClick={() => actionMutation.mutate({ kind: "approve", note: "已核对书面依据" })}
              >
                审批通过（PLATFORM_ADMIN，不得审批自己创建的请求）
              </Button>
              <Button
                danger
                disabled={!hasRole("PLATFORM_ADMIN") || request.status !== "PENDING_APPROVAL"}
                onClick={() => actionMutation.mutate({ kind: "reject", note: "依据不足" })}
              >
                驳回
              </Button>
              <Button
                type="primary"
                disabled={!hasRole("PLATFORM_ADMIN") || request.status !== "APPROVED"}
                onClick={() => {
                  if (window.confirm("确认执行删除？该操作会清理内容并写审计。")) {
                    actionMutation.mutate({ kind: "execute" });
                  }
                }}
              >
                执行删除
              </Button>
            </Space>
            <Typography.Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0 }}>
              当前用户：{me?.display_name}
            </Typography.Paragraph>
          </Card>
        ) : null}
      </Layout.Content>
    </Layout>
  );
}
