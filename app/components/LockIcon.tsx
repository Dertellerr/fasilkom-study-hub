"use client";

import { useAuth } from "./AuthProvider";

export default function LockIcon() {
  const { user } = useAuth();
  if (user) return null;

  return (
    <span className="bp-lock" role="img" aria-label="Perlu login">
      🔒
    </span>
  );
}
