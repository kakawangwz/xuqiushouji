import { Navigate, Route, Routes } from "react-router-dom";
import { Alert, Button, Card, Spin, Typography } from "antd";
import { useAuth } from "../shared/auth/AuthProvider";
import { SessionListPage } from "../features/sessions/SessionListPage";
import { WorkspacePage } from "../features/workspace/WorkspacePage";
import { DeletionRequestsPage } from "../features/admin/DeletionRequests";
import type { ReactElement } from "react";

function RequireAuth({ children }: { children: ReactElement }) {
  const { me, loading, error, retry } = useAuth();
  if (loading) {
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center" }}>
        <Spin />
      </div>
    );
  }
  if (!me) {
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#f5f7fa" }}>
        <Card style={{ width: 460 }}>
          <Typography.Title level={4} style={{ marginTop: 0 }}>
            本地自动登录不可用
          </Typography.Title>
          <Alert
            type="error"
            showIcon
            message={error ?? "无法获取本地演示账号，请确认 API 以 APP_ENV=local/test 启动。"}
            style={{ marginBottom: 16 }}
          />
          <Button type="primary" onClick={retry}>
            重试
          </Button>
        </Card>
      </div>
    );
  }
  return children;
}

export function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <RequireAuth>
            <Navigate to="/sessions" replace />
          </RequireAuth>
        }
      />
      <Route
        path="/sessions"
        element={
          <RequireAuth>
            <SessionListPage />
          </RequireAuth>
        }
      />
      <Route
        path="/sessions/:sessionId"
        element={
          <RequireAuth>
            <WorkspacePage />
          </RequireAuth>
        }
      />
      <Route
        path="/admin/deletions"
        element={
          <RequireAuth>
            <DeletionRequestsPage />
          </RequireAuth>
        }
      />
      <Route path="*" element={<Navigate to="/sessions" replace />} />
    </Routes>
  );
}
