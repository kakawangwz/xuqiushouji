import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  Card,
  Form,
  Input,
  Layout,
  List,
  Modal,
  Select,
  Space,
  Tag,
  Typography,
  message,
} from "antd";
import { PlusOutlined, SafetyCertificateOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { api } from "../../shared/api/client";
import type { ScenarioType, SessionSummary } from "../../shared/api/types";
import { SCENARIO_LABELS, SESSION_STATUS_LABELS } from "../../shared/labels";
import { useAuth } from "../../shared/auth/AuthProvider";
import { ScenarioSelector } from "./ScenarioSelector";
import { ErrorState, Loading } from "../../shared/components/StateViews";
import { queryKeys } from "../../app/queryClient";

interface CreateFormValues {
  title: string;
  scenario_type: ScenarioType;
  org_unit_labels: string;
}

export function SessionListPage() {
  const { me, users, currentSubject, switchUser, hasRole } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm<CreateFormValues>();
  const [scenario, setScenario] = useState<ScenarioType>("NEW_SYSTEM");
  const [switching, setSwitching] = useState(false);

  const onSwitchUser = async (subject: string) => {
    if (subject === currentSubject) return;
    setSwitching(true);
    try {
      await switchUser(subject);
      queryClient.clear();
      navigate("/sessions");
    } catch (err) {
      message.error(err instanceof Error ? err.message : "切换用户失败");
    } finally {
      setSwitching(false);
    }
  };

  const sessionsQuery = useQuery({
    queryKey: queryKeys.sessions(),
    queryFn: () => api.listSessions(),
  });

  const createMutation = useMutation({
    mutationFn: (values: CreateFormValues) =>
      api.createSession({
        title: values.title,
        scenario_type: scenario,
        scope: {
          org_unit_labels: values.org_unit_labels
            ? values.org_unit_labels.split(/[,，\s]+/).filter(Boolean)
            : [],
        },
      }),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      setOpen(false);
      form.resetFields();
      navigate(`/sessions/${created.session_id}`);
    },
    onError: (error: Error) => message.error(error.message),
  });

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Layout.Header
        style={{
          background: "#fff",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          paddingInline: 20,
          borderBottom: "1px solid #f0f0f0",
        }}
      >
        <Typography.Title level={4} style={{ margin: 0 }}>
          医院排班需求收集工作台
        </Typography.Title>
        <Space>
          <Select
            aria-label="切换用户"
            value={currentSubject ?? undefined}
            placeholder={me?.display_name ?? "选择演示账号"}
            loading={switching}
            style={{ minWidth: 240 }}
            onChange={(value) => void onSwitchUser(value)}
            options={users.map((user) => ({
              value: user.subject,
              label: `${user.display_name}（${user.subject}）`,
            }))}
          />
          {hasRole("TENANT_ADMIN", "PLATFORM_ADMIN") ? (
            <Button
              icon={<SafetyCertificateOutlined />}
              onClick={() => navigate("/admin/deletions")}
            >
              受控删除
            </Button>
          ) : null}
        </Space>
      </Layout.Header>
      <Layout.Content style={{ maxWidth: 1080, width: "100%", margin: "0 auto", padding: 20 }}>
        <Card
          title="我的需求收集会话"
          extra={
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>
              新建会话
            </Button>
          }
        >
          {sessionsQuery.isLoading ? <Loading /> : null}
          {sessionsQuery.isError ? (
            <ErrorState message={(sessionsQuery.error as Error).message} />
          ) : null}
          {sessionsQuery.data ? (
            <List<SessionSummary>
              dataSource={sessionsQuery.data.items}
              locale={{ emptyText: "还没有会话，点击“新建会话”开始收集需求" }}
              renderItem={(session) => (
                <List.Item
                  actions={[
                    <Button
                      key="open"
                      type="link"
                      onClick={() => navigate(`/sessions/${session.session_id}`)}
                    >
                      打开
                    </Button>,
                  ]}
                >
                  <List.Item.Meta
                    title={
                      <Space wrap>
                        <span>{session.title}</span>
                        <Tag color={session.status === "CLOSED" ? "default" : "processing"}>
                          {SESSION_STATUS_LABELS[session.status]}
                        </Tag>
                        <Tag>{SCENARIO_LABELS[session.scenario_type]}</Tag>
                        {session.latest_report_version ? (
                          <Tag color="green">报告 V{session.latest_report_version}</Tag>
                        ) : null}
                      </Space>
                    }
                    description={
                      <span className="meta-text">
                        模板 {session.template_code}@{session.template_version} · 会话版本{" "}
                        {session.revision} · 更新于{" "}
                        {new Date(session.updated_at).toLocaleString("zh-CN")}
                      </span>
                    }
                  />
                </List.Item>
              )}
            />
          ) : null}
        </Card>
      </Layout.Content>

      <Modal
        title="新建需求收集会话"
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => form.submit()}
        confirmLoading={createMutation.isPending}
        okText="创建"
        cancelText="取消"
        destroyOnHidden
      >
        <Form<CreateFormValues>
          form={form}
          layout="vertical"
          initialValues={{ scenario_type: "NEW_SYSTEM" }}
          onFinish={(values) => createMutation.mutate(values)}
        >
          <Form.Item
            name="title"
            label="会话标题"
            rules={[{ required: true, message: "请输入会话标题" }]}
          >
            <Input placeholder="例如：住院病区护理排班需求梳理" maxLength={200} />
          </Form.Item>
          <Form.Item label="场景参数（同一通用模板，仅收窄提问范围）" required>
            <ScenarioSelector value={scenario} onChange={setScenario} />
          </Form.Item>
          <Form.Item name="org_unit_labels" label="需求范围（可选，逗号分隔）">
            <Input placeholder="例如：普通病区, ICU" />
          </Form.Item>
        </Form>
      </Modal>
    </Layout>
  );
}
