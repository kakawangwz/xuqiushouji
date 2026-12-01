import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Space, message } from "antd";
import { api, ApiError } from "../../shared/api/client";
import type { SessionDetail } from "../../shared/api/types";
import { queryKeys } from "../../app/queryClient";

const COMMANDS: { command: string; label: string; confirm?: string }[] = [
  { command: "LISTEN", label: "静默倾听" },
  { command: "PAUSE", label: "暂停" },
  {
    command: "RESUME",
    label: "恢复",
    confirm: "恢复后系统会继续主动追问。确定恢复？",
  },
  { command: "REVIEW", label: "阶段复盘" },
  { command: "CLOSE", label: "结束会话", confirm: "结束后会话只读，未决事项会保留。确定结束？" },
];

export function DialogueControls({ session }: { session: SessionDetail }) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: (command: string) =>
      api.controlSession(session.session_id, {
        command,
        expected_session_revision: session.revision,
        reason: "用户通过对话控制",
      }),
    onSuccess: () => {
      message.success("会话状态已更新");
      void queryClient.invalidateQueries({ queryKey: queryKeys.session(session.session_id) });
    },
    onError: (error: Error) => {
      if (error instanceof ApiError && error.code === "VERSION_CONFLICT") {
        message.error("会话版本已变化（409），请刷新后再试");
        void queryClient.invalidateQueries({ queryKey: queryKeys.session(session.session_id) });
        return;
      }
      message.error(error.message);
    },
  });

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      {session.status === "LISTENING" ? (
        <Alert
          type="info"
          showIcon
          message="静默倾听中：消息仍会被解析，但不会自动追问。"
        />
      ) : null}
      {session.status === "PAUSED" ? (
        <Alert type="warning" showIcon message="会话已暂停：只接受恢复或结束命令。" />
      ) : null}
      {session.status === "CLOSED" ? (
        <Alert
          type="error"
          showIcon
          message="会话已结束（只读）。重新开启需要授权操作并写审计。"
        />
      ) : null}
      <Space wrap>
        {COMMANDS.map((item) => (
          <Button
            key={item.command}
            size="small"
            onClick={() => {
              if (item.confirm && !window.confirm(item.confirm)) return;
              mutation.mutate(item.command);
            }}
            disabled={session.status === "CLOSED" && item.command !== "RESUME"}
          >
            {item.label}
          </Button>
        ))}
      </Space>
    </Space>
  );
}
