"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiUrl } from "../lib/api";
import { safeReturnTo, type AuthMode } from "../auth";
import { useAuth } from "../components/AuthProvider";

type LoginResponse = {
  ok?: boolean;
  returnTo?: string;
};

type ErrorInfo = {
  message: string;
  code?: string;
};

type SsoMessage = {
  type?: string;
  ok?: boolean;
  error?: string;
  returnTo?: string;
};

const CAS_ERRORS: Record<string, string> = {
  cas_disabled: "Login SSO belum aktif di server. Hubungi admin.",
  cas_state_invalid: "Sesi login SSO kedaluwarsa. Silakan coba lagi.",
  cas_ticket_missing: "Tiket SSO tidak ditemukan. Silakan coba lagi.",
  cas_invalid_ticket:
    "Tiket SSO tidak valid atau sudah dipakai. Silakan coba lagi.",
  cas_unavailable:
    "Server SSO UI tidak dapat dihubungi. Coba beberapa saat lagi.",
  sso_disabled: "Login SSO belum aktif di server. Hubungi admin.",
  sso_invalid_credentials: "Username atau password SSO UI salah.",
  sso_browser_required:
    "SSO UI meminta verifikasi tambahan. Coba lewat jendela SSO.",
  sso_unavailable:
    "Server SSO UI tidak dapat dihubungi. Coba beberapa saat lagi.",
  sso_failed: "Login SSO gagal diproses. Coba lagi atau gunakan jendela SSO.",
  auth_unavailable: "Server autentikasi tidak dapat dihubungi.",
};

function errorDetails(data: unknown, fallback: string): ErrorInfo {
  if (!data || typeof data !== "object") return { message: fallback };

  const detail = (data as { detail?: unknown }).detail;

  if (typeof detail === "string" && detail.trim()) {
    return { message: detail };
  }

  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const object = detail as {
      code?: unknown;
      message?: unknown;
      msg?: unknown;
    };
    const message =
      typeof object.message === "string"
        ? object.message
        : typeof object.msg === "string"
          ? object.msg
          : fallback;

    return {
      message,
      code: typeof object.code === "string" ? object.code : undefined,
    };
  }

  if (Array.isArray(detail)) {
    const first = detail[0];
    if (first && typeof first === "object") {
      const message = (first as { msg?: unknown }).msg;
      if (typeof message === "string" && message.trim()) {
        return { message };
      }
    }
  }

  return { message: fallback };
}

export default function LoginForm({ initialMode }: { initialMode: AuthMode }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user, loading, mode, refresh } = useAuth();

  const [username, setUsername] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [popupPending, setPopupPending] = useState(false);
  const [needsPopup, setNeedsPopup] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const passwordRef = useRef<HTMLInputElement>(null);
  const popupRef = useRef<Window | null>(null);

  const returnTo = safeReturnTo(searchParams.get("returnTo"));
  const effectiveMode = mode || initialMode;
  const isCas = effectiveMode === "cas";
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

  useEffect(() => {
    function onMessage(event: MessageEvent) {
      if (event.origin !== window.location.origin) return;

      const data = event.data as SsoMessage | null;
      if (!data || data.type !== "stucil:sso") return;

      setPopupPending(false);

      if (data.ok) {
        // AuthProvider akan mengisi user, lalu effect di atas mengarahkan
        // ke halaman yang tadinya terkunci.
        void refresh();
        return;
      }

      setMessage(
        CAS_ERRORS[data.error ?? ""] ?? "Login SSO gagal. Silakan coba lagi.",
      );
      setNeedsPopup(true);
    }

    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [refresh]);

  useEffect(() => {
    if (!popupPending) return;

    const timer = window.setInterval(() => {
      if (popupRef.current && !popupRef.current.closed) return;

      window.clearInterval(timer);
      setPopupPending(false);
      // Jaring pengaman bila postMessage dari popup tidak sampai.
      void refresh();
    }, 1000);

    return () => window.clearInterval(timer);
  }, [popupPending, refresh]);

  function clearPassword() {
    if (passwordRef.current) {
      passwordRef.current.value = "";
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    setNeedsPopup(false);

    const cleanUsername = username.trim();
    const password = passwordRef.current?.value ?? "";

    if (!cleanUsername || !password) {
      setMessage("Username dan password wajib diisi.");
      return;
    }

    setSubmitting(true);
    try {
      const endpoint = isCas ? "/auth/sso/login" : "/auth/mock/login";
      const response = await fetch(apiUrl(endpoint), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          username: cleanUsername,
          password,
          returnTo,
        }),
      });

      const data = (await response
        .json()
        .catch(() => null)) as LoginResponse | null;

      if (!response.ok) {
        if (!data && response.status >= 500) {
          setMessage(
            "Server autentikasi sedang tidak dapat dihubungi. Coba beberapa saat lagi.",
          );
          clearPassword();
          return;
        }
        const info = errorDetails(
          data,
          isCas
            ? "Login SSO gagal. Periksa username dan password."
            : "Login gagal. Periksa username dan password.",
        );

        setMessage(info.message);
        clearPassword();
        passwordRef.current?.focus();

        if (
          isCas &&
          (info.code === "sso_browser_required" ||
            info.code === "sso_failed" ||
            response.status === 409)
        ) {
          setNeedsPopup(true);
        }

        return;
      }

      clearPassword();
      const destination = safeReturnTo(data?.returnTo ?? returnTo);
      await refresh();
      router.replace(destination);
      router.refresh();
    } catch {
      setMessage("Tidak dapat terhubung ke server autentikasi.");
      clearPassword();
      passwordRef.current?.focus();
    } finally {
      setSubmitting(false);
    }
  }

  async function openSsoPopup() {
    setMessage(null);
    setNeedsPopup(false);
    const width = 520;
    const height = 720;
    const left = Math.max(0, window.screenX + (window.outerWidth - width) / 2);
    const top = Math.max(0, window.screenY + (window.outerHeight - height) / 2);
    const url = apiUrl(
      `/auth/cas/login?popup=1&returnTo=${encodeURIComponent(returnTo)}`,
    );
    const popup = window.open(
      "",
      "stucil-sso",
      `popup=yes,width=${width},height=${height},left=${left},top=${top}`,
    );
    if (!popup) {
      setMessage(
        "Popup diblokir browser. Izinkan popup untuk situs ini lalu coba lagi.",
      );
      return;
    }
    try {
      const health = await fetch(apiUrl("/health"), { cache: "no-store" });
      if (!health.ok) throw new Error("backend_down");
    } catch {
      popup.close();
      setMessage(
        process.env.NODE_ENV === "development"
          ? "Server backend belum menyala (port 8000). Jalankan backend dulu lalu coba lagi."
          : "Server autentikasi tidak dapat dihubungi. Coba lagi beberapa saat lagi.",
      );
      return;
    }
    popupRef.current = popup;
    popup.location.href = url;
    popup.focus();
    setPopupPending(true);
  }

  return (
    <div className="sp-login-card">
      <h1>MASUK</h1>

      {isCas ? (
        <p className="sp-login-note">
          Masuk dengan akun SSO UI. Kredensial dikirim ke server STucil untuk
          diverifikasi ke SSO UI, lalu password langsung dibuang dan tidak
          disimpan.
        </p>
      ) : (
        <p className="sp-login-warning" role="note">
          MODE MOCK AKTIF — login ini TIDAK memeriksa akun SSO UI.
        </p>
      )}

      <form
        className="sp-login-form"
        onSubmit={onSubmit}
        method="post"
        noValidate
      >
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
          disabled={submitting || popupPending}
        />

        <label className="sp-label" htmlFor="password">
          PASSWORD
        </label>
        <div className="sp-password">
          <input
            id="password"
            name="password"
            ref={passwordRef}
            type={showPassword ? "text" : "password"}
            className="sp-input"
            placeholder="••••••••"
            autoComplete="current-password"
            onChange={() => setMessage(null)}
            disabled={submitting || popupPending}
          />
          <button
            type="button"
            className="sp-password-toggle"
            onClick={() => setShowPassword((value) => !value)}
            aria-pressed={showPassword}
            aria-label={
              showPassword ? "Sembunyikan password" : "Tampilkan password"
            }
            disabled={submitting || popupPending}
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
          disabled={submitting || popupPending}
        >
          {submitting
            ? isCas
              ? "MEMVERIFIKASI SSO..."
              : "MEMPROSES..."
            : "MASUK"}
        </button>

        {isCas && (
          <>
            <button
              type="button"
              className="sp-btn sp-paper sp-login-submit"
              onClick={() => void openSsoPopup()}
              disabled={submitting || popupPending}
            >
              {popupPending ? "MENUNGGU JENDELA SSO..." : "BUKA JENDELA SSO"}
            </button>

            {popupPending && (
              <p className="sp-hint" aria-live="polite">
                Selesaikan login di jendela SSO. Jendela akan tertutup otomatis
                setelah berhasil.
              </p>
            )}

            {needsPopup && !popupPending && (
              <p className="sp-hint">
                SSO UI meminta verifikasi tambahan. Gunakan tombol jendela SSO
                di atas.
              </p>
            )}
          </>
        )}

        <p className="sp-hint">
          {isCas
            ? "Password hanya dipakai sekali untuk verifikasi. Di produksi, koneksi wajib HTTPS."
            : "Hanya untuk pengembangan lokal: data akun mahasiswa disimulasikan dan password tidak disimpan."}
        </p>
      </form>
    </div>
  );
}
