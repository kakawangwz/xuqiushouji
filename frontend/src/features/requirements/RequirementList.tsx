import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Badge, Button, Collapse, Select, Space, Typography } from "antd";
import { api } from "../../shared/api/client";
import type { RequirementSummary } from "../../shared/api/types";
import {
  AUTHORITY_LABELS,
  DIMENSION_LABELS,
  STATUS_LABELS,
  dimensionLabel,
} from "../../shared/labels";
import {
  AuthorityStatusBadge,
  PriorityBadge,
  StatusBadge,
  TypeBadge,
} from "../../shared/components/Badges";
import { EmptyState, ErrorState, Loading } from "../../shared/components/StateViews";
import { queryKeys } from "../../app/queryClient";

interface Filters {
  status: string[];
  authority_status: string[];
  dimension: string[];
}

export function RequirementList({
  sessionId,
  selectedId,
  onSelect,
}: {
  sessionId: string;
  selectedId: string | null;
  onSelect: (requirement: RequirementSummary) => void;
}) {
  const [filters, setFilters] = useState<Filters>({
    status: [],
    authority_status: [],
    dimension: [],
  });
  const query = useQuery({
    queryKey: queryKeys.requirements(sessionId, filters),
    queryFn: () =>
      api.listRequirements(sessionId, {
        status: filters.status,
        authority_status: filters.authority_status,
        dimension: filters.dimension,
      }),
  });

  const items = useMemo(() => query.data?.items ?? [], [query.data]);

  return (
    <div>
      <Collapse
        size="small"
        ghost
        items={[
          {
            key: "filters",
            label: "筛选（类型/状态/核验/维度）",
            children: (
              <Space direction="vertical" style={{ width: "100%" }}>
                <Select
                  mode="multiple"
                  allowClear
                  placeholder="处理状态"
                  aria-label="按处理状态筛选"
                  style={{ width: "100%" }}
                  value={filters.status}
                  onChange={(value) => setFilters((prev) => ({ ...prev, status: value }))}
                  options={Object.entries(STATUS_LABELS).map(([value, label]) => ({
                    value,
                    label,
                  }))}
                />
                <Select
                  mode="multiple"
                  allowClear
                  placeholder="制度核验状态"
                  aria-label="按制度核验状态筛选"
                  style={{ width: "100%" }}
                  value={filters.authority_status}
                  onChange={(value) =>
                    setFilters((prev) => ({ ...prev, authority_status: value }))
                  }
                  options={Object.entries(AUTHORITY_LABELS).map(([value, label]) => ({
                    value,
                    label,
                  }))}
                />
                <Select
                  mode="multiple"
                  allowClear
                  placeholder="业务维度"
                  aria-label="按业务维度筛选"
                  style={{ width: "100%" }}
                  value={filters.dimension}
                  onChange={(value) => setFilters((prev) => ({ ...prev, dimension: value }))}
                  options={Object.entries(DIMENSION_LABELS).map(([value, label]) => ({
                    value,
                    label,
                  }))}
                />
              </Space>
            ),
          },
        ]}
      />

      {query.isLoading ? <Loading /> : null}
      {query.isError ? <ErrorState message={(query.error as Error).message} /> : null}

      {query.data ? (
        <>
          <div className="badge-row" style={{ margin: "8px 0" }}>
            <Badge count={`共 ${query.data.stats.total}`} showZero color="#1677ff" />
            <Badge
              count={`已确认 ${query.data.stats.by_status.CONFIRMED ?? 0}`}
              showZero
              color="#52c41a"
            />
            <Badge
              count={`待核验 ${query.data.stats.by_authority.TO_VERIFY ?? 0}`}
              showZero
              color="#fa541c"
            />
            <Badge
              count={`冲突 ${query.data.stats.by_status.CONFLICT ?? 0}`}
              showZero
              color="#f5222d"
            />
          </div>

          {items.length === 0 ? (
            <EmptyState description="还没有需求事项，在中间对话区描述排班诉求后会生成需求卡" />
          ) : null}

          {items.map((item) => (
            <div
              key={item.requirement_id}
              role="button"
              tabIndex={0}
              aria-label={`需求 ${item.display_no} ${item.title}`}
              className={`requirement-card${selectedId === item.requirement_id ? " selected" : ""}`}
              onClick={() => onSelect(item)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") onSelect(item);
              }}
            >
              <Typography.Text strong>
                {item.display_no} · {item.title}
              </Typography.Text>
              <div className="badge-row" style={{ marginTop: 6 }}>
                <TypeBadge type={item.requirement_type} />
                <StatusBadge status={item.status} />
                <AuthorityStatusBadge status={item.authority_status} />
                <PriorityBadge priority={item.priority} priorityStatus={item.priority_status} />
              </div>
              <div className="meta-text">
                {dimensionLabel(item.dimension_code)} · 版本 V{item.version_no} · 证据{" "}
                {item.evidence_count} 条
                {item.open_conflict_count > 0 ? ` · 未决冲突 ${item.open_conflict_count}` : ""} ·
                更新于 {new Date(item.updated_at).toLocaleString("zh-CN")}
              </div>
              <Button
                type="link"
                size="small"
                style={{ paddingLeft: 0 }}
                onClick={(event) => {
                  event.stopPropagation();
                  onSelect(item);
                }}
              >
                查看详情与版本链
              </Button>
            </div>
          ))}
        </>
      ) : null}
    </div>
  );
}
