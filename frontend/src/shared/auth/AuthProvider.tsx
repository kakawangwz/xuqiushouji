/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, clearToken, getToken, setToken } from "../api/client";
import type { DevUser, MeResponse } from "../api/types";

interface AuthContextValue {
  me: MeResponse | null;
  users: DevUser[];
  currentSubject: string | null;
  loading: boolean;
  error: string | null;
  retry: () => void;
  switchUser: (subject: string) => Promise<void>;
  hasRole: (...roles: string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function requestedSubject(): string | null {
  return new URLSearchParams(window.location.search).get("as");
}

function removeAsParam(): void {
  const url = new URL(window.location.href);
  if (!url.searchParams.has("as")) return;
  url.searchParams.delete("as");
  window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
}

async function loadIdentity(): Promise<{
  me: MeResponse;
  users: DevUser[];
  currentSubject: string | null;
}> {
  const [me, users] = await Promise.all([api.me(), api.devUsers()]);
  const matched = users.find((user) => user.display_name === me.display_name);
  return { me, users, currentSubject: matched?.subject ?? null };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [users, setUsers] = useState<DevUser[]>([]);
  const [currentSubject, setCurrentSubject] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  const bootstrap = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const requested = requestedSubject();
      if (requested) {
        clearToken();
        const loggedIn = await api.devLogin(requested);
        setToken(loggedIn.access_token);
        removeAsParam();
        const identity = await loadIdentity();
        setMe(identity.me);
        setUsers(identity.users);
        setCurrentSubject(loggedIn.subject);
        return;
      }
      if (getToken()) {
        const identity = await loadIdentity();
        setMe(identity.me);
        setUsers(identity.users);
        setCurrentSubject(identity.currentSubject);
        return;
      }
      const loggedIn = await api.devLogin();
      setToken(loggedIn.access_token);
      const identity = await loadIdentity();
      setMe(identity.me);
      setUsers(identity.users);
      setCurrentSubject(loggedIn.subject);
    } catch (err) {
      clearToken();
      setMe(null);
      setUsers([]);
      setCurrentSubject(null);
      setError(err instanceof Error ? err.message : "本地自动登录不可用");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void bootstrap();
  }, [bootstrap]);

  const retry = useCallback(() => {
    void bootstrap();
  }, [bootstrap]);

  const switchUser = useCallback(async (subject: string) => {
    setError(null);
    try {
      clearToken();
      const loggedIn = await api.devLogin(subject);
      setToken(loggedIn.access_token);
      const identity = await loadIdentity();
      setMe(identity.me);
      setUsers(identity.users);
      setCurrentSubject(loggedIn.subject);
    } catch (err) {
      clearToken();
      setMe(null);
      setUsers([]);
      setCurrentSubject(null);
      setError(err instanceof Error ? err.message : "切换用户失败");
      throw err;
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      me,
      users,
      currentSubject,
      loading,
      error,
      retry,
      switchUser,
      hasRole: (...roles: string[]) => Boolean(me?.roles.some((role) => roles.includes(role))),
    }),
    [me, users, currentSubject, loading, error, retry, switchUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
