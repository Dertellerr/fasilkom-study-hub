import { NextResponse, type NextRequest } from "next/server";

const backendUrl = (process.env.BACKEND_URL || "http://localhost:8000").replace(
  /\/+$/,
  "",
);

// Halaman terkunci diverifikasi ke backend Python. Proxy hanya mengatur
// routing; validasi sesi tetap dilakukan oleh FastAPI.
export async function proxy(request: NextRequest) {
  const cookie = request.headers.get("cookie") ?? "";

  try {
    const response = await fetch(`${backendUrl}/api/auth/me`, {
      headers: cookie ? { cookie } : undefined,
      cache: "no-store",
    });

    if (response.ok) {
      const data = (await response.json()) as { authenticated?: boolean };
      if (data.authenticated) {
        return NextResponse.next();
      }
    }
  } catch {
    // Backend tidak tersedia: perlakukan sebagai belum login.
  }

  const loginUrl = new URL("/login", request.url);
  loginUrl.searchParams.set(
    "returnTo",
    `${request.nextUrl.pathname}${request.nextUrl.search}`,
  );
  return NextResponse.redirect(loginUrl);
}

export const config = {
  // Tugas sengaja tidak dikunci agar pengunjung bisa melihat papan kosong
  // dan diarahkan ke login saat mencoba menambah tugas. Data tetap dijaga
  // oleh endpoint /api/tasks.
  matcher: ["/kalender/:path*", "/materi/:path*"],
};
