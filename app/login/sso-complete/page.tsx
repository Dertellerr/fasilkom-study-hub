import type { Metadata } from "next";
import { Suspense } from "react";
import SsoComplete from "./SsoComplete";

export const metadata: Metadata = { title: "Login SSO · STucil" };

export default function SsoCompletePage() {
  return (
    <Suspense
      fallback={
        <main className="sp-page">
          <div className="sp-login">
            <div className="sp-login-card sp-login-loading" aria-live="polite">
              MENUTUP JENDELA...
            </div>
          </div>
        </main>
      }
    >
      <SsoComplete />
    </Suspense>
  );
}
