import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { type AuthMode } from "../auth";
import Panda from "../components/Panda";
import LoginForm from "./LoginForm";

export const metadata: Metadata = { title: "Masuk · STucil" };

const AUTH_MODE: AuthMode =
  (process.env.NEXT_PUBLIC_AUTH_MODE || "cas").toLowerCase() === "mock"
    ? "mock"
    : "cas";

export default function LoginPage() {
  return (
    <main className="sp-page">
      <Link href="/" className="sp-btn sp-paper sp-login-back">
        &lt; BERANDA
      </Link>
      <div className="sp-login">
        <Panda className="sp-login-panda" />
        <Suspense
          fallback={
            <div className="sp-login-card sp-login-loading" aria-live="polite">
              MEMUAT...
            </div>
          }
        >
          <LoginForm initialMode={AUTH_MODE} />
        </Suspense>
      </div>
      <div className="sp-grass" />
    </main>
  );
}
