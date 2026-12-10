// Pemanggil REST backend FastAPI (lewat rewrite /api Next.js). Cookie sesi
// SSO ikut terkirim; error backend diubah jadi pesan yang ramah pengguna.

import { apiUrl } from "./api";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function errorFrom(res: Response): Promise<ApiError> {
  if (res.status === 401) {
    return new ApiError(401, "Sesi berakhir. Masuk lagi untuk melanjutkan.");
  }
  let message =
    res.status >= 500
      ? "Backend error atau sedang mati. Lihat terminal backend untuk detailnya."
      : "Permintaan gagal. Coba lagi.";
  try {
    const data = (await res.json()) as { detail?: unknown };
    const detail = data.detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      message = String((detail as { message: unknown }).message);
    } else if (Array.isArray(detail)) {
      message = "Isian tidak valid. Periksa lagi lalu simpan.";
    } else if (res.status === 404 && typeof detail === "string") {
      // Rute tidak dikenal FastAPI: backend yang berjalan masih kode lama.
      message =
        process.env.NODE_ENV === "development"
          ? "Fitur ini belum ada di backend yang sedang berjalan. Setelah git pull, pasang ulang " +
            "dependensi backend (`pip install -r backend/requirements.txt`) lalu nyalakan ulang uvicorn di port 8000."
          : "Fitur ini belum ada di backend yang sedang berjalan. Coba lagi beberapa saat lagi.";
    }
  } catch {
    // Badan respons bukan JSON: pakai pesan umum.
  }
  return new ApiError(res.status, message);
}

export async function apiSend(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      ...init,
      credentials: "include",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      0,
      "Server tidak bisa dihubungi. Pastikan backend berjalan.",
    );
  }
  if (!res.ok) throw await errorFrom(res);
  return res;
}

export async function apiJson<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const res = await apiSend(path, {
    method,
    headers:
      body === undefined
        ? { Accept: "application/json" }
        : { Accept: "application/json", "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return (await res.json()) as T;
}

// Kirim berkas sebagai body mentah; nama berkas di header X-File-Name.
export async function apiUpload<T>(
  path: string,
  method: string,
  blob: Blob,
  name: string,
) {
  const res = await apiSend(path, {
    method,
    headers: {
      Accept: "application/json",
      "Content-Type": blob.type || "application/octet-stream",
      // Header HTTP hanya boleh ASCII; backend men-decode ulang.
      "X-File-Name": encodeURIComponent(name),
    },
    body: blob,
  });
  return (await res.json()) as T;
}

// Simpan blob sebagai berkas unduhan.
export function saveBlobAs(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
