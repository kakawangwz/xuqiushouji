import { useQuery } from "@tanstack/react-query";
import { Card, Space, Tag, Typography } from "antd";
import { api } from "../../shared/api/client";
import type { QuestionNode } from "../../shared/api/types";
import { dimensionLabel } from "../../shared/labels";
import { queryKeys } from "../../app/queryClient";

const NODE_STATUS_LABELS: Record<string, string> = {
  NOT_STARTED: "未开始",
  READY: "可提问",
  ASKED: "已提问",
  ENOUGH_INFO: "信息足够",
  DEFERRED: "已延后",
  SKIPPED: "已跳过",
  NOT_APPLICABLE: "不适用",
  BLOCKED: "阻塞",
};

export function QuestionPlanPanel({ sessionId }: { sessionId: string }) {
  const planQuery = useQuery({
    queryKey: queryKeys.questionPlan(sessionId),
    queryFn: () => api.getQuestionPlan(sessionId),
  });

  if (planQuery.isLoading) return <Typography.Text type="secondary">加载问题计划…</Typography.Text>;
  if (!planQuery.data) return <Typography.Text type="secondary">无问题计划</Typography.Text>;

  const plan = planQuery.data;
  return (
    <Card size="small" title="动态问题计划（只读，每轮只问一个主要问题）">
      <Typography.Paragraph>
        <Typography.Text strong>下一问：</Typography.Text>
        {plan.next_question_text ?? "暂无（可继续补充信息或生成报告）"}
      </Typography.Paragraph>
      <Typography.Text type="secondary">
        计划版本 {plan.plan_revision} · 已跳过/延后的问题不会自动重复追问
      </Typography.Text>
      <div style={{ maxHeight: 260, overflowY: "auto", marginTop: 8 }}>
        {plan.nodes.map((node: QuestionNode) => (
          <div key={node.question_id} style={{ padding: "6px 0", borderBottom: "1px dashed #f0f0f0" }}>
            <Space wrap size={4}>
              <Tag color={node.status === "ENOUGH_INFO" ? "green" : node.status === "ASKED" ? "blue" : "default"}>
                {NODE_STATUS_LABELS[node.status] ?? node.status}
              </Tag>
              {node.partial ? <Tag color="orange">部分收集</Tag> : null}
              <Typography.Text>{dimensionLabel(node.dimension_code)}</Typography.Text>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {String(node.coverage.text_zh ?? "")}
              </Typography.Text>
            </Space>
            {node.missing_fields.length > 0 && (node.status === "ASKED" || node.partial) ? (
              <div className="meta-text" style={{ marginTop: 2 }}>
                待补充：
                {node.missing_fields.map((field) => field.label_zh || field.field_code).join("、")}
              </div>
            ) : null}
          </div>
        ))}
      </div>
    </Card>
  );
}
