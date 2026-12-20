import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Card, List, Select, Space, Tabs, Tag, Typography } from "antd";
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
  const [impactFilter, setImpactFilter] = useState<string[]>([]);
  const [conflictStatusFilter, setConflictStatusFilter] = useState<string[]>([]);
  const [followUpStatusFilter, setFollowUpStatusFilter] = useState<string[]>([]);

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

  return (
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
                renderItem={(conflict: ConflictDto) => (
                  <Card
                    size="small"
                    style={{ marginBottom: 8 }}
                    title={
                      <Space>
                        <Tag color={IMPACT_LABELS[conflict.impact_level].color}>
                          {IMPACT_LABELS[conflict.impact_level].text}
                        </Tag>
                        <Tag>{conflict.conflict_type}</Tag>
                        <Tag color={conflict.status === "OPEN" ? "red" : "green"}>{conflict.status}</Tag>
                      </Space>
                    }
                  >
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
                    {conflict.status === "RESOLVED" ? (
                      <Typography.Text type="secondary">解决：{conflict.resolution_summary}</Typography.Text>
                    ) : null}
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
                  <List.Item>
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
                      description={
                        <span className="meta-text">责任角色：{item.responsible_role ?? "未指定"}</span>
                      }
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
  );
}
