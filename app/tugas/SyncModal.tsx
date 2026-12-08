"use client";

import { useEffect, useState, type FormEvent } from "react";

export type SyncMode = "live" | "mock" | "fallback";

export type SyncInfo = {
  ok: boolean;
  mode: SyncMode;
  requiresPassword: boolean;
  mock: boolean;
};

const MODE_COPY: Record<SyncMode, string> = {
  live: "Tugas dari akun SCELE-mu akan masuk ke papan ini tanpa menghapus tugas manual.",
  fallback:
    "Tugas ditarik dari SCELE. Bila SCELE tidak dapat dihubungi, data contoh akan dipakai.",
  mock: "Mode contoh aktif di server. Data tugas contoh akan dimuat tanpa menghubungi SCELE.",
};

export default function SyncModal({
  info,
  infoLoading,
  infoError,
  syncing,
  error,
  defaultUsername,
  onRetryInfo,
  onClose,
  onSubmit,
  modeCopy = MODE_COPY,
  title = "SYNC SCELE",
  submitLabel = "SYNC SCELE",
  busyLabel = "MENYINKRONKAN...",
}: {
  info: SyncInfo | null;
  infoLoading: boolean;
  infoError: string | null;
  syncing: boolean;
  error: string | null;
  defaultUsername: string;
  onRetryInfo: () => void;
  onClose: () => void;
  onSubmit: (username: string, password: string) => void;
  /** Penjelasan per mode; default untuk papan Tugas. */
  modeCopy?: Record<SyncMode, string>;
  title?: string;
  submitLabel?: string;
  busyLabel?: string;
}) {
  const [username, setUsername] = useState(defaultUsername);
  const [password, setPassword] = useState("");

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !syncing) onClose();
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, syncing]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!info) return;
    onSubmit(username.trim() || defaultUsername, password);
  }

  const needsCredentials = info?.requiresPassword ?? true;
  const disabled = syncing || infoLoading || !info;

  return (
    <div
      className="sp-modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !syncing) onClose();
      }}
    >
      <div
        className="sp-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sync-modal-title"
      >
        <div className="sp-modal-head">
          <h2 id="sync-modal-title" className="sp-modal-title">
            {title}
          </h2>
          <button
            type="button"
            className="sp-modal-close"
            onClick={onClose}
            disabled={syncing}
            aria-label="Tutup modal sync SCELE"
          >
            ×
          </button>
        </div>

        <p className="sp-card-sub" style={{ marginTop: 12 }}>
          {info ? modeCopy[info.mode] : "Memeriksa mode sinkronisasi..."}
        </p>

        {infoError && (
          <p className="sp-modal-error" role="alert">
            {infoError}{" "}
            <button type="button" className="sp-task-link" onClick={onRetryInfo}>
              COBA LAGI
            </button>
          </p>
        )}

        <form className="sp-modal-form" onSubmit={handleSubmit}>
          {info && needsCredentials && (
            <>
              <label className="sp-field">
                <span className="sp-label">USERNAME SCELE</span>
                <input
                  className="sp-input"
                  type="text"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  maxLength={120}
                  autoComplete="username"
                  disabled={syncing}
                  required
                />
              </label>

              <label className="sp-field">
                <span className="sp-label">PASSWORD SCELE</span>
                <input
                  className="sp-input"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  maxLength={256}
                  autoComplete="current-password"
                  placeholder="Dipakai sekali, tidak disimpan"
                  autoFocus
                  disabled={syncing}
                  required
                />
              </label>

              <p className="sp-sync-hint">
                Password hanya dipakai sekali untuk login ke SCELE, lalu
                dibuang. STucil tidak menyimpan password, cookie SCELE, atau
                sesi CAS.
              </p>
            </>
          )}

          {info?.mode === "mock" && (
            <p className="sp-sync-hint">
              Server sedang memakai data contoh, jadi tidak perlu password.
            </p>
          )}

          {error && (
            <p className="sp-modal-error" role="alert">
              {error}
            </p>
          )}

          <div className="sp-modal-actions">
            <button
              type="button"
              className="sp-btn sp-white"
              onClick={onClose}
              disabled={syncing}
            >
              BATAL
            </button>
            <button
              type="submit"
              className="sp-btn sp-tangerine"
              disabled={disabled}
            >
              {syncing ? busyLabel : submitLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
