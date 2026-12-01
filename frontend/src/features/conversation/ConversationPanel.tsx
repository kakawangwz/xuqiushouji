import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Input, Space, Tag, Typography, message } from "antd";
import { useEffect, useRef } from "react";
import { api, ApiError } from "../../shared/api/client";
import type { MessageDto, SessionStatus } from "../../shared/api/types";
import { useWorkspaceStore } from "../../shared/state/workspaceStore";
import { queryKeys } from "../../app/queryClient";

const PROCESSING_LABELS: Record<string, string> = {
  RECEIVED: "已接收",
  QUEUED: "排队中",
  PROCESSING: "解析中",
  RETRY_WAIT: "等待重试",
  COMPLETED: "已完成",
  FAILED_FINAL: "处理失败",
  SKIPPED_PROCESSING: "已跳过",
};

export function ConversationPanel({
  sessionId,
  messages,
  sessionStatus,
  selectedMessageId,
  onSelectMessage,
}: {
  sessionId: string;
  messages: MessageDto[];
  sessionStatus: SessionStatus;
  selectedMessageId: string | null;
  onSelectMessage: (messageId: string) => void;
}) {
  const queryClient = useQueryClient();
  const draft = useWorkspaceStore((state) => state.composerDraft);
  const setDraft = useWorkspaceStore((state) => state.setComposerDraft);
  const clearSelectedMessage = useWorkspaceStore((state) => state.clearSelectedMessage);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length]);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.messages(sessionId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.requirements(sessionId, {}) });
  };

  const sendMutation = useMutation({
    mutationFn: (content: string) => api.sendMessage(sessionId, content),
    onSuccess: () => {
      setDraft("");
      // Sending a message means the user expects that message's analysis next;
      // release any historical pin so the panel follows the new latest.
      clearSelectedMessage();
      invalidate();
    },
    onError: (error: Error) => {
      if (error instanceof ApiError && error.code === "SENSITIVE_CONTENT_REQUIRES_REDACTION") {
        message.error("消息包含禁止采集的敏感内容，未保存。请改写后再发送。");
        return;
      }
      message.error(error.message);
    },
  });

  const retryMutation = useMutation({
    mutationFn: (messageId: string) => api.retryMessage(messageId),
    onSuccess: invalidate,
    onError: (error: Error) => message.error(error.message),
  });
  const skipMutation = useMutation({
    mutationFn: (messageId: string) => api.skipProcessing(messageId),
    onSuccess: invalidate,
    onError: (error: Error) => message.error(error.message),
  });

  const disabled = sessionStatus === "CLOSED" || sessionStatus === "PAUSED";

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div className="workspace-panel-body" aria-live="polite">
        {messages.length === 0 ? (
          <Typography.Paragraph type="secondary">
            会话尚未开始。请用自然语言描述排班的现状、班次、人员配置或规则。
          </Typography.Paragraph>
        ) : null}
        {messages.map((item) => {
          const isUser = item.sender_type === "USER";
          return (
            <div
              key={item.message_id}
              role={isUser ? "button" : undefined}
              tabIndex={isUser ? 0 : undefined}
              aria-label={isUser ? `用户消息 ${item.message_order}` : undefined}
              className={`message-bubble ${item.sender_type.toLowerCase()}${
                selectedMessageId === item.message_id ? " selected" : ""
              }`}
              onClick={() => isUser && onSelectMessage(item.message_id)}
              onKeyDown={(event) => {
                if (isUser && (event.key === "Enter" || event.key === " ")) {
                  onSelectMessage(item.message_id);
                }
              }}
            >
              <div style={{ whiteSpace: "pre-wrap" }}>{item.content_redacted}</div>
              <div style={{ marginTop: 4 }}>
                {isUser ? (
                  <Space size={4} wrap>
                    <Tag>#{item.input_seq ?? "-"}</Tag>
                    <Tag color={item.processing_status === "FAILED_FINAL" ? "red" : "default"}>
                      {PROCESSING_LABELS[item.processing_status] ?? item.processing_status}
                    </Tag>
                    {item.content_status === "REDACTED" ? <Tag color="orange">已脱敏</Tag> : null}
                    {item.processing_status === "FAILED_FINAL" ? (
                      <>
                        <Button size="small" onClick={(event) => {
                          event.stopPropagation();
                          retryMutation.mutate(item.message_id);
                        }}>
                          重试
                        </Button>
                        <Button size="small" danger onClick={(event) => {
                          event.stopPropagation();
                          skipMutation.mutate(item.message_id);
                        }}>
                          跳过
                        </Button>
                      </>
                    ) : null}
                  </Space>
                ) : null}
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      <div style={{ padding: 10, borderTop: "1px solid #f0f0f0", flex: "none" }}>
        {disabled ? (
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 8 }}
            message={
              sessionStatus === "PAUSED"
                ? "会话已暂停：只接受“恢复/结束”控制命令。"
                : "会话已结束（只读）。"
            }
          />
        ) : null}
        <Input.TextArea
          aria-label="输入排班需求描述"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="例如：普通病区夜班至少 3 个护士，从 2 个改成 3 个；报表先放后面。"
          autoSize={{ minRows: 2, maxRows: 5 }}
          maxLength={2000}
          disabled={disabled}
          showCount
        />
        <div style={{ marginTop: 8, display: "flex", justifyContent: "space-between" }}>
          <span className="meta-text">
            消息按发送顺序逐条处理；低置信字段不会自动确认。
          </span>
          <Button
            type="primary"
            loading={sendMutation.isPending}
            disabled={disabled || !draft.trim()}
            onClick={() => sendMutation.mutate(draft.trim())}
          >
            发送
          </Button>
        </div>
      </div>
    </div>
  );
}
