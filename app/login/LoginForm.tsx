"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiUrl } from "../lib/api";
import { safeReturnTo, type AuthMode } from "../auth";
import { useAuth } from "../components/AuthProvider";

type LoginResponse = {
  ok?: boolean;
  returnTo?: string;
  detail?: unknown;
};

const CAS_ERRORS: Record<string, string> = {
  cas_disabled: "Login SSO belum aktif di server. Hubungi admin.",
  cas_state_invalid: "Sesi login SSO kedaluwarsa. Silakan coba lagi.",
  cas_ticket_missing: "Tiket SSO tidak ditemukan. Silakan coba lagi.",
  cas_invalid_ticket: "Tiket SSO tidak valid atau sudah dipakai. Silakan coba lagi.",
  cas_unavailable: "Server SSO UI tidak dapat dihubungi. Coba beberapa saat lagi.",
  auth_unavailable: "Server autentikasi tidak dapat dihubungi.",
};

function detailMessage(data: unknown, fallback: string): string {
  if (!data || typeof data !== "object") return fallback;

  const detail = (data as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;

  if (Array.isArray(detail)) {
    const first = detail[0];
    if (first && typeof first === "object") {
      const message = (first as { msg?: unknown }).msg;
      if (typeof message === "string" && message.trim()) return message;
    }
  }

  return fallback;
}

export default function LoginForm({ initialMode }: { initialMode: AuthMode }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user, loading, mode, refresh } = useAuth();

  const [username, setUsername] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const returnTo = safeReturnTo(searchParams.get("returnTo"));
  const effectiveMode = mode || initialMode;
  const queryError = searchParams.get("error");
  const queryMessage = queryError
    ? (CAS_ERRORS[queryError] ?? "Login gagal. Silakan coba lagi.")
    : null;
  const errorText = message ?? queryMessage;

  useEffect(() => {
    if (!loading && user) {
      router.replace(returnTo);
    }
  }, [loading, user, router, returnTo]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);

    const formData = new FormData(event.currentTarget);
    const cleanUsername = username.trim();
    // Password dibaca langsung dari form, tidak disimpan di React state.
    const password = String(formData.get("password") ?? "");
    if (!cleanUsername || !password) {
      setMessage("Username dan password wajib diisi.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await fetch(apiUrl("/auth/mock/login"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          username: cleanUsername,
          password,
          returnTo,
        }),
      });

      const data = (await response.json().catch(() => null)) as LoginResponse;
      if (!response.ok) {
        setMessage(
          detailMessage(data, "Login gagal. Periksa username dan password."),
        );
        return;
      }

      await refresh();
      const destination = safeReturnTo(data?.returnTo ?? returnTo);
      router.replace(destination);
      router.refresh();
    } catch {
      setMessage("Tidak dapat terhubung ke server autentikasi.");
    } finally {
      setSubmitting(false);
    }
  }

  const casHref = apiUrl(
    `/auth/cas/login?returnTo=${encodeURIComponent(returnTo)}`,
  );

  return (
    <div className="sp-login-card">
      <h1>MASUK</h1>

      {effectiveMode === "cas" ? (
        <>
          <p className="sp-login-note">
            Masuk memakai akun SSO UI. Username dan password diketik di halaman
            resmi SSO UI, bukan di STucil.
          </p>
          <a href={casHref} className="sp-btn sp-hot sp-login-submit">
            MASUK DENGAN SSO UI
          </a>
        </>
      ) : (
        <form className="sp-login-form" onSubmit={onSubmit} noValidate>
          <p className="sp-login-warning" role="note">
            MODE MOCK AKTIF — login ini TIDAK memeriksa akun SSO UI.
          </p>

          <label className="sp-label" htmlFor="username">
            USERNAME SSO UI
          </label>
          <input
            id="username"
            name="username"
            className="sp-input"
            placeholder="nama.mahasiswa"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={username}
            onChange={(event) => {
              setUsername(event.target.value);
              setMessage(null);
            }}
          />

          <label className="sp-label" htmlFor="password">
            PASSWORD
          </label>
          <div className="sp-password">
            <input
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              className="sp-input"
              placeholder="••••••••"
              autoComplete="current-password"
              onChange={() => setMessage(null)}
            />
            <button
              type="button"
              className="sp-password-toggle"
              onClick={() => setShowPassword((value) => !value)}
              aria-pressed={showPassword}
              aria-label={
                showPassword ? "Sembunyikan password" : "Tampilkan password"
              }
            >
              {showPassword ? "SEMBUNYIKAN" : "LIHAT"}
            </button>
          </div>

          {errorText && (
            <p className="sp-error" role="alert" aria-live="polite">
              {errorText}
            </p>
          )}

          <button
            type="submit"
            className="sp-btn sp-hot sp-login-submit"
            disabled={submitting}
          >
            {submitting ? "MEMPROSES..." : "MASUK (MODE MOCK)"}
          </button>

          <p className="sp-hint">
            Hanya untuk pengembangan lokal: data akun mahasiswa disimulasikan
            dan password tidak disimpan. Untuk login sungguhan, matikan mode
            mock lalu masuk lewat SSO UI.
          </p>
        </form>
      )}

      {effectiveMode === "cas" && errorText && (
        <p className="sp-error" role="alert" aria-live="polite">
          {errorText}
        </p>
      )}
    </div>
  );
}
