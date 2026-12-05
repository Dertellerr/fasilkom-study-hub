/** Base URL REST API. Default `/api` diteruskan oleh rewrites Next.js. */
export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "/api").replace(
  /\/+$/,
  "",
);

export function apiUrl(path: string): string {
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}
