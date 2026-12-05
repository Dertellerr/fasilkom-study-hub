"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { loginHref } from "../auth";
import { useAuth } from "./AuthProvider";

export default function AuthStatus({
  variant = "home",
}: {
  variant?: "home" | "sub";
}) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();

  const buttonClass =
    variant === "sub" ? "sp-btn sp-paper auth-logout" : "bp-small auth-logout";
  const loginClass =
    variant === "sub" ? "sp-btn sp-hot" : "bp-small bp-hot";

  if (loading) {
    return (
      <span className="auth-loading" aria-live="polite">
        MEMERIKSA...
      </span>
    );
  }

  if (!user) {
    return (
      <Link href={loginHref(pathname || "/")} className={loginClass}>
        MASUK
      </Link>
    );
  }

  return (
    <div className="auth-status">
      <span className="auth-identity">
        <span className="auth-name" title={user.name}>
          {user.name}
        </span>
        <span className="auth-user" title={user.username}>
          {user.username}
        </span>
      </span>
      <button
        type="button"
        className={buttonClass}
        onClick={() => void logout()}
      >
        KELUAR
      </button>
    </div>
  );
}
