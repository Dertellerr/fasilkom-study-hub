// Panggil backend FastAPI dari route server Next.js (mis. app/api/ai/baca),
// dengan cookie sesi milik pengguna yang sedang meminta. Hanya untuk kode
// server; dari browser pakai app/lib/http.ts.

import { AiError } from "./ai";

const BACKEND_URL = (process.env.BACKEND_URL || "http://localhost:8000").replace(/\/+$/, "");

export async function backendFetch(request: Request, path: string): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}/api${path}`, {
      headers: { cookie: request.headers.get("cookie") ?? "" },
      cache: "no-store",
    });
  } catch {
    throw new AiError("Backend tidak bisa dihubungi. Pastikan backend berjalan.", 502);
  }
  if (res.status === 401) throw new AiError("Sesi berakhir. Masuk lagi untuk melanjutkan.", 401);
  if (res.status === 404) throw new AiError("Source tidak ditemukan di akunmu.", 404);
  if (!res.ok) throw new AiError("Backend error. Lihat terminal backend untuk detailnya.", 502);
  return res;
}
