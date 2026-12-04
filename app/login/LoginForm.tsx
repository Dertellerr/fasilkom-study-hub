"use client";

import { useState, type FormEvent } from "react";

// Untuk sekarang hanya tampilan: belum ada autentikasi sungguhan.
export default function LoginForm() {
  const [message, setMessage] = useState<string | null>(null);

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const username = String(data.get("username") ?? "").trim();
    const password = String(data.get("password") ?? "");
    if (!username || !password) {
      setMessage("Username dan password wajib diisi.");
      return;
    }
    setMessage("Fitur login belum tersedia. Sabar ya, sedang dibuat!");
  }

  return (
    <form className="sp-login-card" onSubmit={onSubmit} noValidate>
      <h1>MASUK</h1>

      <label className="sp-label" htmlFor="username">
        USERNAME
      </label>
      <input
        id="username"
        name="username"
        className="sp-input"
        placeholder="username"
        autoComplete="username"
      />

      <label className="sp-label" htmlFor="password">
        PASSWORD
      </label>
      <input
        id="password"
        name="password"
        type="password"
        className="sp-input"
        placeholder="••••••••"
        autoComplete="current-password"
      />

      <button type="submit" className="sp-btn sp-hot">
        MASUK &gt;
      </button>

      {message && (
        <p className="sp-error" role="alert">
          {message}
        </p>
      )}

      <p className="sp-hint">Login pakai username &amp; password (tanpa SSO).</p>
    </form>
  );
}
