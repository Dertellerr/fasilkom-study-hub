export type AuthMode = "mock" | "cas";

/** Bikin URL login sambil membawa tujuan awal. */
export function loginHref(returnTo: string): string {
  return `/login?returnTo=${encodeURIComponent(returnTo)}`;
}

/**
 * Hanya izinkan path internal. Dipakai di client dan backend agar
 * parameter returnTo tidak bisa dipakai sebagai open redirect.
 */
export function safeReturnTo(
  value: string | null | undefined,
  fallback = "/",
): string {
  if (!value) return fallback;

  const trimmed = value.trim();
  if (!trimmed || trimmed.length > 2048) return fallback;
  if (!trimmed.startsWith("/") || trimmed.startsWith("//")) return fallback;
  if (trimmed.includes("\\")) return fallback;
  if (/[\u0000-\u001f\u007f]/.test(trimmed)) return fallback;
  if (trimmed.startsWith("/login")) return fallback;

  return trimmed;
}
