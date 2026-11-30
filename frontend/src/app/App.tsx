import { Navigate, Route, Routes } from "react-router-dom";
import { Spin } from "antd";
import { LoginPage, useAuth } from "../shared/auth/AuthProvider";
import { SessionListPage } from "../features/sessions/SessionListPage";
import { WorkspacePage } from "../features/workspace/WorkspacePage";
import { DeletionRequestsPage } from "../features/admin/DeletionRequests";
import type { ReactElement } from "react";

function RequireAuth({ children }: { children: ReactElement }) {
  const { me, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center" }}>
        <Spin />
      </div>
    );
  }
  if (!me) return <Navigate to="/login" replace />;
  return children;
}

export function App() {
  const { me, loading } = useAuth();
  return (
    <Routes>
      <Route
        path="/login"
        element={loading ? <Spin /> : me ? <Navigate to="/sessions" replace /> : <LoginPage />}
      />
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
