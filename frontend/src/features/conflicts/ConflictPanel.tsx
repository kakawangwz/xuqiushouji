import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  Card,
  Form,
  Input,
  List,
  Modal,
  Select,
  Space,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { api } from "../../shared/api/client";
import type { ConflictDto, FollowUpDto } from "../../shared/api/types";
import { IMPACT_LABELS } from "../../shared/labels";
import { EmptyState, ErrorState, Loading } from "../../shared/components/StateViews";
import { queryKeys } from "../../app/queryClient";

export function ConflictPanel({
  sessionId,
  onSelectRequirement,
}: {
  sessionId: string;
  onSelectRequirement?: (requirementId: string) => void;
}) {
  const queryClient = useQueryClient();
  const [resolving, setResolving] = useState<ConflictDto | null>(null);
  const [impactFilter, setImpactFilter] = useState<string[]>([]);
  const [conflictStatusFilter, setConflictStatusFilter] = useState<string[]>([]);
  const [followUpStatusFilter, setFollowUpStatusFilter] = useState<string[]>([]);
  const [form] = Form.useForm();

  const conflictsQuery = useQuery({
    queryKey: queryKeys.conflicts(sessionId),
    queryFn: () => api.listConflicts(sessionId),
  });
  const followUpsQuery = useQuery({
    queryKey: queryKeys.followUps(sessionId),
    queryFn: () => api.listFollowUps(sessionId),
  });

  const conflicts = useMemo(() => {
    const rows = conflictsQuery.data?.items ?? [];
    return rows.filter(
      (row) =>
        (impactFilter.length === 0 || impactFilter.includes(row.impact_level)) &&
        (conflictStatusFilter.length === 0 || conflictStatusFilter.includes(row.status)),
    );
  }, [conflictsQuery.data, impactFilter, conflictStatusFilter]);

  const followUps = useMemo(() => {
    const rows = followUpsQuery.data?.items ?? [];
    return rows.filter(
      (row) => followUpStatusFilter.length === 0 || followUpStatusFilter.includes(row.status),
    );
  }, [followUpsQuery.data, followUpStatusFilter]);

  const resolveMutation = useMutation({
    mutationFn: (summary: string) =>
      api.resolveConflict(resolving!.conflict_id, {
        resolution_summary: summary,
        resulting_requirement_ids: resolving!.participants.map((p) => p.requirement_id),
        expected_versions: {},
      }),
    onSuccess: () => {
      message.success("冲突已解决；相关需求回到待确认/待澄清，不会直接恢复已确认");
      setResolving(null);
      void queryClient.invalidateQueries({ queryKey: queryKeys.conflicts(sessionId) });
      void queryClient.invalidateQueries({ queryKey: ["requirements"] });
    },
    onError: (error: Error) => message.error(error.message),
  });

  const followUpMutation = useMutation({
    mutationFn: (input: { id: string; expected: string; status: string }) =>
      api.updateFollowUp(input.id, { expected_status: input.expected, status: input.status }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.followUps(sessionId) });
    },
    onError: (error: Error) => message.error(error.message),
  });

  return (
    <>
      <Tabs
        size="small"
      items={[
        {
          key: "conflicts",
          label: `冲突 (${conflictsQuery.data?.items.length ?? 0})`,
          children: conflictsQuery.isLoading ? (
            <Loading />
          ) : conflictsQuery.isError ? (
            <ErrorState message={(conflictsQuery.error as Error).message} />
          ) : (
            <>
              <Space wrap style={{ marginBottom: 8 }}>
                <Select
                  mode="multiple"
                  allowClear
                  placeholder="影响等级"
                  aria-label="按冲突影响等级筛选"
                  style={{ minWidth: 160 }}
                  value={impactFilter}
                  onChange={setImpactFilter}
                  options={Object.entries(IMPACT_LABELS).map(([value, label]) => ({
                    value,
                    label: label.text,
                  }))}
                />
                <Select
                  mode="multiple"
                  allowClear
                  placeholder="冲突状态"
                  aria-label="按冲突状态筛选"
                  style={{ minWidth: 160 }}
                  value={conflictStatusFilter}
                  onChange={setConflictStatusFilter}
                  options={[
                    { value: "OPEN", label: "待处理" },
                    { value: "RESOLVED", label: "已解决" },
                  ]}
                />
              </Space>
              <List
                dataSource={conflicts}
                locale={{ emptyText: <EmptyState description="暂无冲突" /> }}
              renderItem={(conflict) => (
                <Card size="small" style={{ marginBottom: 8 }} title={
                  <Space>
                    <Tag color={IMPACT_LABELS[conflict.impact_level].color}>
                      {IMPACT_LABELS[conflict.impact_level].text}
                    </Tag>
                    <Tag>{conflict.conflict_type}</Tag>
                    <Tag color={conflict.status === "OPEN" ? "red" : "green"}>{conflict.status}</Tag>
                  </Space>
                }>
                  <Typography.Paragraph>{conflict.description}</Typography.Paragraph>
                  <Typography.Text type="secondary">涉及：</Typography.Text>
                  <Space wrap size={4}>
                    {conflict.participants.map((participant) => (
                      <Button
                        key={participant.requirement_id}
                        type="link"
                        size="small"
                        style={{ padding: 0 }}
                        onClick={() => onSelectRequirement?.(participant.requirement_id)}
                      >
                        {participant.display_no || participant.requirement_id}
                      </Button>
                    ))}
                  </Space>
                  {conflict.resolution_question ? (
                    <Typography.Paragraph type="warning">{conflict.resolution_question}</Typography.Paragraph>
                  ) : null}
                  {conflict.status === "OPEN" ? (
                    <Button size="small" type="primary" onClick={() => setResolving(conflict)}>
                      记录解决结论
                    </Button>
                  ) : (
                    <Typography.Text type="secondary">解决：{conflict.resolution_summary}</Typography.Text>
                  )}
                </Card>
              )}
            />
            </>
          ),
        },
        {
          key: "follow-ups",
          label: `待跟进 (${followUpsQuery.data?.items.length ?? 0})`,
          children: followUpsQuery.isLoading ? (
            <Loading />
          ) : (
            <>
              <Space wrap style={{ marginBottom: 8 }}>
                <Select
                  mode="multiple"
                  allowClear
                  placeholder="跟进状态"
                  aria-label="按跟进状态筛选"
                  style={{ minWidth: 160 }}
                  value={followUpStatusFilter}
                  onChange={setFollowUpStatusFilter}
                  options={[
                    { value: "OPEN", label: "待处理" },
                    { value: "RESOLVED", label: "已解决" },
                  ]}
                />
              </Space>
              <List<FollowUpDto>
                dataSource={followUps}
                locale={{ emptyText: <EmptyState description="暂无待跟进事项" /> }}
              renderItem={(item) => (
                <List.Item
                  actions={[
                    <Button
                      key="resolve"
                      size="small"
                      disabled={item.status !== "OPEN"}
                      onClick={() =>
                        followUpMutation.mutate({
                          id: item.follow_up_id,
                          expected: item.status,
                          status: "RESOLVED",
                        })
                      }
                    >
                      标记已解决
                    </Button>,
                  ]}
                >
                  <List.Item.Meta
                    title={
                      <Space>
                        <Tag color={item.status === "OPEN" ? "purple" : "green"}>{item.status}</Tag>
                        <Tag>{item.follow_up_type}</Tag>
                        <Button
                          type="link"
                          size="small"
                          style={{ padding: 0 }}
                          onClick={() => onSelectRequirement?.(item.requirement_id)}
                        >
                          {item.requirement_display_no ?? item.requirement_id}
                        </Button>
                        <span>· {item.todo}</span>
                      </Space>
                    }
                    description={<span className="meta-text">责任角色：{item.responsible_role ?? "未指定"}</span>}
                  />
                </List.Item>
              )}
            />
            </>
          ),
        },
        ]}
        onChange={(key) => {
          if (key === "conflicts") void conflictsQuery.refetch();
          else void followUpsQuery.refetch();
        }}
      />
      <Modal
        title="冲突解决记录"
        open={Boolean(resolving)}
        onCancel={() => setResolving(null)}
        onOk={() => form.submit()}
        okText="保存结论"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={form} layout="vertical" onFinish={(values: { summary: string }) => resolveMutation.mutate(values.summary)}>
          <Form.Item name="summary" label="解决结论（必填）" rules={[{ required: true, message: "请填写结论" }]}>
            <Input.TextArea rows={3} maxLength={2000} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
