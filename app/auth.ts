// Nanti diganti dengan status login yang asli.
export const LOGGED_IN = false;

// Menu terkunci: kalau belum login, arahkan ke halaman login
// dan ingat tujuan awalnya supaya bisa kembali setelah masuk.
export function target(href: string, locked?: boolean) {
  return locked && !LOGGED_IN
    ? `/login?returnTo=${encodeURIComponent(href)}`
    : href;
}
