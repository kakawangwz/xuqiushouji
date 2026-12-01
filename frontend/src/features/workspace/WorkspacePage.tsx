import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Layout, Space, Tabs, Tag, Typography, message } from "antd";
import { ArrowLeftOutlined } from "@ant-design/icons";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../shared/api/client";
import { subscribeSessionEvents } from "../../shared/api/sse";
import type { SseState } from "../../shared/api/sse";
import type { RequirementSummary, SessionStatus } from "../../shared/api/types";
import { SESSION_STATUS_LABELS } from "../../shared/labels";
import { ErrorState, Loading } from "../../shared/components/StateViews";
import { RequirementList } from "../requirements/RequirementList";
import { RequirementDetailDrawer } from "../requirements/RequirementDetail";
import { ConversationPanel } from "../conversation/ConversationPanel";
import { DialogueControls } from "../conversation/DialogueControls";
import { QuestionPlanPanel } from "../conversation/QuestionPlanPanel";
import { AnalysisPanel } from "../analysis/AnalysisPanel";
import { ConflictPanel } from "../conflicts/ConflictPanel";
import { ReportPanel } from "../reports/ReportPanel";
import { useWorkspaceStore } from "../../shared/state/workspaceStore";
import { queryKeys } from "../../app/queryClient";
import { deriveAnalysisSelection } from "./analysisSelection";

export function WorkspacePage() {
  const { sessionId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [sseState, setSseState] = useState<SseState>("CONNECTING");
  const [rightTab, setRightTab] = useState("analysis");
  const [centerTab, setCenterTab] = useState("conversation");

  const selectedRequirementId = useWorkspaceStore((state) => state.selectedRequirementId);
  const setSelectedRequirement = useWorkspaceStore((state) => state.setSelectedRequirement);
  const selectedMessageId = useWorkspaceStore((state) => state.selectedMessageId);
  const setSelectedMessage = useWorkspaceStore((state) => state.setSelectedMessage);
  const clearSelectedMessage = useWorkspaceStore((state) => state.clearSelectedMessage);

  const sessionQuery = useQuery({
    queryKey: queryKeys.session(sessionId),
    queryFn: () => api.getSession(sessionId),
    enabled: Boolean(sessionId),
  });
  const messagesQuery = useQuery({
    queryKey: queryKeys.messages(sessionId),
    queryFn: () => api.listMessages(sessionId),
    enabled: Boolean(sessionId),
  });

  useEffect(() => {
    // A pinned message belongs to the session where it was selected. Do not
    // let it leak into another session; keep draft/requirement/tab state.
    clearSelectedMessage();
  }, [sessionId, clearSelectedMessage]);

  useEffect(() => {
    if (!sessionId) return;
    const unsubscribe = subscribeSessionEvents(sessionId, {
      onEvent: (event) => {
        const type = event.event;
        if (type.startsWith("requirement.") || type === "authority.verified") {
          void queryClient.invalidateQueries({ queryKey: ["requirements", sessionId] });
          void queryClient.invalidateQueries({ queryKey: ["requirement"] });
          void queryClient.invalidateQueries({ queryKey: queryKeys.conflicts(sessionId) });
        } else if (type.startsWith("analysis.") || type === "processing.failed") {
          void queryClient.invalidateQueries({ queryKey: ["analysis"] });
          void queryClient.invalidateQueries({ queryKey: queryKeys.messages(sessionId) });
        } else if (type.startsWith("message.") || type === "agent.message.completed") {
          void queryClient.invalidateQueries({ queryKey: queryKeys.messages(sessionId) });
        } else if (type === "question_plan.updated") {
          void queryClient.invalidateQueries({ queryKey: queryKeys.questionPlan(sessionId) });
        } else if (type === "session.state_changed") {
          void queryClient.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
        } else if (type.startsWith("conflict.")) {
          void queryClient.invalidateQueries({ queryKey: queryKeys.conflicts(sessionId) });
          void queryClient.invalidateQueries({ queryKey: queryKeys.followUps(sessionId) });
        } else if (type === "report.ready") {
          void queryClient.invalidateQueries({ queryKey: queryKeys.reports(sessionId) });
        }
      },
      onState: setSseState,
      onResetRequired: () => {
        message.warning("事件窗口已过期，正在重新获取最新快照");
        void queryClient.invalidateQueries();
      },
    });
    return unsubscribe;
  }, [sessionId, queryClient]);

  if (sessionQuery.isLoading) return <Loading tip="加载会话…" />;
  if (sessionQuery.isError) {
    return (
      <div style={{ padding: 24 }}>
        <ErrorState message={(sessionQuery.error as Error).message} />
        <Button onClick={() => navigate("/sessions")}>返回会话列表</Button>
      </div>
    );
  }
  const session = sessionQuery.data;
  if (!session) return null;

  const messages = messagesQuery.data?.items ?? [];
  const { analysisMessageId, selectedInSession, latestUserMessageId } =
    deriveAnalysisSelection({
      selectedMessageId,
      messages,
    });
  const isPinned = selectedInSession !== null;
  const hasNewer =
    isPinned && latestUserMessageId !== null && latestUserMessageId !== selectedInSession;

  const onSelectRequirement = (requirement: RequirementSummary) => {
    setSelectedRequirement(requirement.requirement_id);
    setRightTab("analysis");
  };

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Layout.Header
        style={{
          background: "#fff",
          borderBottom: "1px solid #f0f0f0",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          paddingInline: 12,
          height: 56,
        }}
      >
        <Space>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/sessions")} aria-label="返回会话列表" />
          <Typography.Title level={5} style={{ margin: 0 }}>
            {session.title}
          </Typography.Title>
          <Tag color={session.status === "CLOSED" ? "default" : "processing"}>
            {SESSION_STATUS_LABELS[session.status as SessionStatus]}
          </Tag>
          <Tag>会话版本 {session.revision}</Tag>
          <Tag>问题计划 {session.question_plan_revision}</Tag>
          <Tag>{session.template_code}@{session.template_version}</Tag>
        </Space>
        <Space>
          <Tag color={sseState === "OPEN" ? "green" : sseState === "CLOSED" ? "default" : "orange"}>
            {sseState === "OPEN" ? "实时连接" : "连接中断，正在恢复"}
          </Tag>
        </Space>
      </Layout.Header>

      <div className="workspace-root">
        <section className="workspace-panel" aria-label="需求清单">
          <div className="workspace-header">
            <h2>需求清单</h2>
            <span className="meta-text">按类型 / 处理状态 / 制度核验 / 维度筛选</span>
          </div>
          <div className="workspace-panel-body">
            <RequirementList
              sessionId={sessionId}
              selectedId={selectedRequirementId}
              onSelect={onSelectRequirement}
              onLocateSource={(messageId) => {
                setSelectedMessage(messageId);
                setCenterTab("conversation");
                setRightTab("analysis");
              }}
            />
          </div>
        </section>

        <section className="workspace-panel" aria-label="对话区">
          <div className="workspace-header">
            <h2>对话区</h2>
            <DialogueControls session={session} />
          </div>
          <Tabs
            size="small"
            activeKey={centerTab}
            onChange={setCenterTab}
            style={{ padding: "0 8px", flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}
            items={[
              {
                key: "conversation",
                label: "对话",
                children: (
                  <div style={{ height: "calc(100vh - 220px)", minHeight: 320 }}>
                    <ConversationPanel
                      sessionId={sessionId}
                      messages={messages}
                      sessionStatus={session.status as SessionStatus}
                      selectedMessageId={selectedMessageId}
                      onSelectMessage={(messageId) => {
                        setSelectedMessage(messageId);
                        setRightTab("analysis");
                      }}
                    />
                  </div>
                ),
              },
              {
                key: "plan",
                label: "问题计划与控制",
                children: (
                  <div style={{ maxHeight: "calc(100vh - 220px)", overflowY: "auto" }}>
                    <QuestionPlanPanel sessionId={sessionId} />
                  </div>
                ),
              },
            ]}
          />
        </section>

        <section className="workspace-panel" aria-label="本轮意图理解">
          <div className="workspace-header">
            <h2>本轮意图理解 / 冲突 / 报告</h2>
          </div>
          <div className="workspace-panel-body">
            <Tabs
              size="small"
              activeKey={rightTab}
              onChange={setRightTab}
              items={[
                {
                  key: "analysis",
                  label: "理解",
                  children: (
                    <AnalysisPanel
                      messageId={analysisMessageId}
                      isPinned={isPinned}
                      hasNewer={hasNewer}
                      onReturnLatest={clearSelectedMessage}
                      onLocateMessage={(messageId) => {
                        setSelectedMessage(messageId);
                        setCenterTab("conversation");
                      }}
                    />
                  ),
                },
                {
                  key: "conflicts",
                  label: "冲突 / 跟进",
                  children: (
                    <ConflictPanel
                      sessionId={sessionId}
                      onSelectRequirement={(requirementId) => setSelectedRequirement(requirementId)}
                    />
                  ),
                },
                {
                  key: "reports",
                  label: "报告",
                  children: <ReportPanel sessionId={sessionId} sessionTitle={session.title} />,
                },
              ]}
            />
          </div>
        </section>
      </div>

      <RequirementDetailDrawer
        requirementId={selectedRequirementId}
        onClose={() => setSelectedRequirement(null)}
        onLocateSource={(messageId) => {
          setSelectedMessage(messageId);
          setCenterTab("conversation");
          setRightTab("analysis");
        }}
      />
    </Layout>
  );
}
