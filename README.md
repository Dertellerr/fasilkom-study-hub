# STucil — Fasilkom Study Hub

Platform belajar mahasiswa Fasilkom UI. Frontend memakai Next.js App Router
(TypeScript, Tailwind CSS), backend memakai FastAPI. Autentikasi default memakai
CAS SSO UI. Mode `mock` hanya tersedia sebagai opt-in pengembangan lokal dan
tidak pernah aktif di produksi.

## Arsitektur

```
Browser
  │  fetch /api/* (same-origin, cookie HttpOnly)
  ▼
Next.js (Vercel) ── rewrite /api/* ──► FastAPI (Railway/Render/Fly.io)
  │                                      │
  └─ UI, client state, header login      ├─ CAS SSO UI
                                         ├─ sesi JWT HttpOnly
                                         └─ profil mahasiswa
```

- `app/` hanya berisi UI dan client state. Tidak ada Route Handler/API Route
  untuk autentikasi.
- `backend/routers/` berisi endpoint REST, `backend/services/` berisi CAS,
  sesi, dan mock user, `backend/schemas/` berisi kontrak JSON, dan
  `backend/models/` berisi model domain.
- Browser memanggil `NEXT_PUBLIC_API_URL` (default `/api`). Next.js meneruskan
  `/api/*` ke `BACKEND_URL` lewat `rewrites`, sehingga cookie sesi tetap
  first-party dan tidak bergantung pada third-party cookie.
- Tidak ada perubahan skema database. Profil disimpan di signed JWT HttpOnly;
  password tidak pernah disimpan atau dikirim ke backend pada mode CAS.

## Menjalankan Lokal

### 1. Backend FastAPI

```powershell
python -m venv backend/.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

Cek: <http://localhost:8000/api/health> dan <http://localhost:8000/docs>.

### 2. Frontend Next.js

```powershell
npm install
Copy-Item .env.example .env.local
npm run dev
```

Buka <http://localhost:3000/login>.

### Mode CAS (default)

`AUTH_MODE=cas` dan `NEXT_PUBLIC_AUTH_MODE=cas`.

Alur:

1. Pengguna menekan **MASUK DENGAN SSO UI**.
2. Browser diarahkan ke `https://sso.ui.ac.id/cas2/login`.
3. Setelah berhasil, CAS mengembalikan `ticket` ke
   `PUBLIC_APP_URL/api/auth/cas/callback`.
4. Backend memvalidasi ticket **sekali** ke `serviceValidate` memakai service
   URL yang sama.
5. Backend membuat sesi JWT HttpOnly dan mengarahkan pengguna kembali ke
   halaman awal (`returnTo`).

Pada mode ini form username/password tidak ditampilkan di STucil. Password
hanya diketik di halaman resmi SSO UI. Ini sesuai protokol CAS dan menghindari
penyimpanan kredensial.

Daftarkan/whitelist service URL berikut di sisi SSO UI:

```
https://<domain-frontend>/api/auth/cas/callback
```

Isi `CAS_SERVICE_URL` secara eksplisit bila domain callback berbeda dari
`PUBLIC_APP_URL`.

Untuk memastikan autentikasi benar-benar diperiksa (bukan memakai sesi SSO yang
sudah ada), set `CAS_RENEW=true`. SSO UI akan meminta login ulang.

### Mode Mock (khusus pengembangan)

Mode ini **tidak memeriksa akun SSO sama sekali** dan selalu ditolak bila
`ENVIRONMENT=production`.

Aktifkan secara eksplisit:

```env
AUTH_MODE=mock
NEXT_PUBLIC_AUTH_MODE=mock
```

- Username contoh: `budi.santoso`.
- Password apa pun yang tidak kosong.
- Profil (nama, username, NPM, fakultas, prodi) disimulasikan.
- NPM mock deterministik berformat `2406xxxxxx`.
- Halaman login menampilkan peringatan besar bahwa mode mock aktif.

## Environment Variables

### Frontend (Vercel)

| Variable | Contoh | Keterangan |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | `/api` | Base URL REST dari browser. Biarkan `/api` agar lewat rewrite. |
| `NEXT_PUBLIC_AUTH_MODE` | `cas` | Build-time; harus sama dengan `AUTH_MODE` backend. `mock` hanya untuk dev. |
| `BACKEND_URL` | `https://stucil-api.up.railway.app` | Target rewrite server Next.js. Jangan diekspos ke client. |

### Backend (Railway/Render/Fly.io)

| Variable | Contoh | Keterangan |
| --- | --- | --- |
| `AUTH_MODE` | `cas` | Default `cas`. `mock` hanya untuk dev dan ditolak di produksi. |
| `SESSION_SECRET` | string acak ≥ 32 karakter | Wajib untuk produksi. |
| `PUBLIC_APP_URL` | `https://stucil.vercel.app` | Origin frontend, dipakai untuk service URL CAS. |
| `CAS_URL` | `https://sso.ui.ac.id/cas2` | Base URL CAS UI. |
| `CAS_VERSION` | `2.0` | Sesuai referensi. |
| `CAS_SERVICE_URL` | opsional | Override service URL callback. |
| `CAS_RENEW` | `false` | `true` memaksa SSO UI meminta login ulang saat pengujian. |
| `COOKIE_SECURE` | `true` | Otomatis true bila `PUBLIC_APP_URL` HTTPS. |
| `CORS_ORIGINS` | `https://stucil.vercel.app` | Hanya perlu bila backend dipanggil langsung. |
| `ENVIRONMENT` | `production` | Mengaktifkan validasi secret. |

Salin `backend/.env.example` dan `.env.example` sebagai titik awal.

## Deployment

### Vercel (frontend)

1. Import repo, framework Next.js.
2. Set `BACKEND_URL`, `NEXT_PUBLIC_API_URL=/api`, dan
   `NEXT_PUBLIC_AUTH_MODE=cas` pada Environment Variables.
3. Deploy. Rewrite `/api/*` akan meneruskan request ke backend.

### Railway / Render / Fly.io (backend)

1. Root directory: `backend`.
2. Build: `pip install -r requirements.txt`.
3. Start: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT` dari root repo
   (sesuaikan bila root directory diatur ke `backend`: gunakan
   `uvicorn main:app --host 0.0.0.0 --port $PORT`).
4. Set environment backend, lalu deploy.
5. Pastikan `PUBLIC_APP_URL` sama persis dengan origin frontend dan service
   callback sudah di-whitelist SSO UI.

## Keamanan

- Password tidak disimpan di database, cookie, localStorage, atau log.
- Sesi memakai JWT HS256 di cookie `HttpOnly`, `SameSite=Lax`, dan `Secure`
  pada HTTPS.
- `returnTo` divalidasi agar tidak menjadi open redirect.
- State CAS disimpan di cookie HttpOnly berumur pendek dan diverifikasi saat
  callback.
- Endpoint `/api/auth/*` mengirim `Cache-Control: no-store`.
- Untuk produksi, tetap tambahkan rate limiting di platform/reverse proxy dan
  rotasi `SESSION_SECRET` secara berkala.

## Tes

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
npm run lint
npm run build
```
