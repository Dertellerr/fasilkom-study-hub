"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";

type SsoMessage = {
  type: "stucil:sso";
  ok: boolean;
  error?: string;
  returnTo?: string;
};

/**
 * Halaman penutup untuk login lewat popup SSO.
 *
 * Halaman ini tidak menampilkan apa pun yang penting: ia memberi tahu jendela
 * induk bahwa login selesai (atau gagal), lalu menutup popup. Bila popup tidak
 * bisa menutup dirinya, pengguna melihat tombol tutup manual.
 */
export default function SsoComplete() {
  const searchParams = useSearchParams();
  const [closed, setClosed] = useState(false);
  const sent = useRef(false);

  const ok = searchParams.get("ok") === "1";
  const error = searchParams.get("error") ?? undefined;
  const returnTo = searchParams.get("returnTo") ?? undefined;

  useEffect(() => {
    if (sent.current) return;
    sent.current = true;

    const message: SsoMessage = { type: "stucil:sso", ok, error, returnTo };

    if (window.opener && !window.opener.closed) {
      window.opener.postMessage(message, window.location.origin);
    }

    window.close();

    const timer = window.setTimeout(() => setClosed(true), 400);
    return () => window.clearTimeout(timer);
  }, [ok, error, returnTo]);

  return (
    <main className="sp-page">
      <div className="sp-login">
        <div className="sp-login-card sp-sso-complete" role="status">
          <h1>{ok ? "BERHASIL" : "GAGAL"}</h1>
          <p className="sp-login-note">
            {ok
              ? "Login SSO selesai. Jendela ini akan tertutup otomatis."
              : "Login SSO belum berhasil. Kembali ke halaman masuk untuk mencoba lagi."}
          </p>
          {closed && (
            <p className="sp-hint">
              Jendela tidak tertutup otomatis?{" "}
              <button
                type="button"
                className="sp-link-button"
                onClick={() => window.close()}
              >
                Tutup jendela
              </button>
            </p>
          )}
        </div>
      </div>
      <div className="sp-grass" />
    </main>
  );
}
