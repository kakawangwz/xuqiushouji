import { Alert, Empty, Spin } from "antd";
import type { ReactNode } from "react";

export function Loading({ tip = "加载中…" }: { tip?: string }) {
  return (
    <div style={{ padding: 24, textAlign: "center" }}>
      <Spin tip={tip}>
        <div style={{ minHeight: 48 }} />
      </Spin>
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return <Alert type="error" showIcon message="加载失败" description={message} style={{ margin: 12 }} />;
}

export function EmptyState({ description, children }: { description: string; children?: ReactNode }) {
  return <Empty description={description}>{children}</Empty>;
}
