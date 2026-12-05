"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import { apiUrl } from "../lib/api";
import type { AuthMode } from "../auth";

export type AuthUser = {
  username: string;
  name: string;
  role: string;
  npm?: string | null;
  nip?: string | null;
  orgCode?: string | null;
  faculty?: string | null;
  studyProgram?: string | null;
};

type MeResponse = {
  authenticated: boolean;
  user?: AuthUser | null;
  mode?: AuthMode;
};

type LogoutResponse = {
  ok?: boolean;
  logoutUrl?: string | null;
};

type AuthContextValue = {
  user: AuthUser | null;
  mode: AuthMode;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

// Default CAS: jangan pernah menampilkan form lokal kecuali mode mock
// diaktifkan secara eksplisit.
const INITIAL_MODE: AuthMode =
  (process.env.NEXT_PUBLIC_AUTH_MODE || "cas").toLowerCase() === "mock"
    ? "mock"
    : "cas";

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [mode, setMode] = useState<AuthMode>(INITIAL_MODE);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const response = await fetch(apiUrl("/auth/me"), {
        credentials: "include",
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const data = (await response.json()) as MeResponse;
      setUser(data.authenticated ? (data.user ?? null) : null);
      if (data.mode === "mock" || data.mode === "cas") {
        setMode(data.mode);
      }
      setError(null);
    } catch {
      setUser(null);
      setError("Tidak dapat terhubung ke server autentikasi.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Sinkronisasi awal dengan server auth (external system). Setiap
    // perubahan state terjadi setelah fetch selesai, bukan saat render.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    try {
      const response = await fetch(apiUrl("/auth/logout"), {
        method: "POST",
        credentials: "include",
      });
      const data = (await response.json().catch(() => ({}))) as LogoutResponse;
      setUser(null);

      if (typeof data.logoutUrl === "string" && data.logoutUrl) {
        window.location.assign(data.logoutUrl);
        return;
      }
    } catch {
      setUser(null);
    }

    router.replace("/");
    router.refresh();
  }, [router]);

  const value = useMemo<AuthContextValue>(
    () => ({ user, mode, loading, error, refresh, logout }),
    [user, mode, loading, error, refresh, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth harus dipakai di dalam AuthProvider.");
  }
  return context;
}
