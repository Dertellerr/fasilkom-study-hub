# STucil — Fasilkom Study Hub

Platform belajar mahasiswa Fasilkom UI. Frontend memakai Next.js App Router
(TypeScript, Tailwind CSS), backend memakai FastAPI. Autentikasi default memakai
CAS SSO UI. Mode `mock` hanya tersedia sebagai opt-in pengembangan lokal dan
tidak pernah aktif di produksi.

## Latar Belakang Masalah & Sasaran Pengguna

Mahasiswa Fasilkom UI (khususnya tingkat awal) harus berpindah-pindah antar banyak platform untuk kebutuhan kuliah sehari-hari: **SCELE** untuk tugas dan materi dosen/asdos, **SLCM** untuk jadwal kuliah, catatan pribadi yang tersebar, serta arsip soal terdahulu yang sulit dicari dan dilatih secara terstruktur.

**STucil (Fasilkom Study Hub)** menyatukan seluruh kebutuhan belajar tersebut dalam satu portal dengan akun **SSO UI** yang sama:

- **Tugas & Materi (Sync SCELE)** — menarik daftar assignment dan materi mata kuliah langsung dari SCELE ke papan progres.
- **Kalender (Sync SLCM)** — menyinkronkan jadwal kuliah mingguan dari SLCM dan menambah jadwal kuis/acara manual.
- **Catatan & Source Terdahulu** — menyimpan catatan per pertemuan, sticky note, serta berkas PDF/DOCX/PPTX yang teksnya diekstrak otomatis.
- **Chat Panda & Gym** — asisten AI yang membaca materi Source dan menghasilkan latihan soal pilihan ganda interaktif beserta pelacakan streak dan akurasi.

## Teknologi di Luar Materi Kelas & Alasan Pemilihan

Proyek ini menggabungkan beberapa teknologi di luar materi dasar kelas:

1. **Next.js (App Router, TypeScript, Tailwind CSS)** — dipakai untuk frontend agar halaman dapat dipecah per fitur secara modular, type-safe, dan memiliki `rewrites` `/api/*` agar request ke backend tetap same-origin.
2. **FastAPI + SQLAlchemy (SQLite / PostgreSQL)** — dipakai sebagai REST API backend karena cepat, terstruktur dengan validasi skema Pydantic, serta mendukung ORM lintas database (SQLite untuk dev, PostgreSQL/Supabase untuk produksi).
3. **Autentikasi CAS SSO UI + JWT HttpOnly** — dipilih agar mahasiswa cukup masuk dengan akun UI tanpa membuat akun baru, sementara sesi tersimpan aman di cookie `HttpOnly` bertanda tangan JWT.
4. **Integrasi SCELE (`httpx` + `BeautifulSoup`) & SLCM (OAuth 2.0 PKCE Keycloak)** — menyinkronkan tugas, materi, dan jadwal kuliah asli dari sistem kampus langsung ke database pengguna.
5. **Ekstraksi Dokumen (`pypdf` + XML parser) & OpenRouter AI (`json_schema`)** — mengekstrak isi berkas PDF/DOCX/PPTX di backend lalu memanfaatkannya untuk Chat Panda dan pembuatan soal Gym terstruktur dalam format JSON.

## Tim Pengembang

- **Dimas Pamungkas Mulyono**
- **Cealsy Rachmania**
- **Syamil Athaya Ramadhan**

## Arsitektur

```
Browser
  │  fetch /api/* (same-origin, cookie HttpOnly)
  ▼
Next.js (Vercel) ── rewrite /api/* ──► FastAPI (Railway/Render/Fly.io)
  │                                      │
  └─ UI, client state, header login      ├─ CAS SSO UI
                                         ├─ sesi JWT HttpOnly
                                         ├─ profil mahasiswa
                                         └─ database (SQLAlchemy)
```

- `app/` hanya berisi UI dan client state. Tidak ada Route Handler/API Route
  untuk autentikasi, dan tidak ada ORM/client database JavaScript (Prisma,
  Drizzle, `@supabase/supabase-js`, dan sejenisnya).
- `backend/routers/` berisi endpoint REST, `backend/services/` berisi CAS,
  sesi, mock user, logika Gym, dan logika Tugas, `backend/schemas/` berisi
  kontrak JSON,
  `backend/models/` berisi model domain, dan `backend/db.py` mengelola koneksi
  SQLAlchemy serta inisialisasi tabel.
- Browser memanggil `NEXT_PUBLIC_API_URL` (default `/api`). Next.js meneruskan
  `/api/*` ke `BACKEND_URL` lewat `rewrites`, sehingga cookie sesi tetap
  first-party dan tidak bergantung pada third-party cookie.
- Profil disimpan di signed JWT HttpOnly; password tidak pernah disimpan, dan
  pada mode CAS hanya diteruskan sekali dalam memori dari form STucil ke SSO
  UI.

## Menjalankan Lokal

### 1. Backend FastAPI

```powershell
python -m venv backend/.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

Cek: <http://localhost:8000/api/health> dan <http://localhost:8000/docs>.
Database SQLite development dibuat otomatis di `data/stucil.db`. Untuk
membuatnya manual: `backend\.venv\Scripts\python.exe -m backend.db init`.
**Menjalankan backend + frontend sekaligus (Windows, opsional):**

````powershell
powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1
Task sekali saja agar keduanya otomatis jalan tiap login Windows, sembunyi
di background (tanpa jendela terminal), restart sendiri bila crash, dan
dipicu ulang tiap 1 menit sebagai jaring pengaman:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-autostart.ps1
````

Log-nya ada di `backend/logs/backend-service.log` dan
`backend/logs/frontend-service.log`. Untuk melepas:
`powershell -ExecutionPolicy Bypass -File scripts\uninstall-autostart.ps1`.
Alternatif sekali jalan untuk frontend+backend sekaligus di jendela
terpisah: `powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1`.

### 2. Frontend Next.js

```powershell
npm install
Copy-Item .env.example .env.local
npm run dev
```

Buka <http://localhost:3000/login>.

### Setup di mesin baru (clone / setelah `git pull`)

File berikut **tidak ikut Git** dan harus disiapkan sekali di tiap mesin:
`backend/.venv/`, `backend/.env`, `.env.local`, `node_modules/`, dan
`data/stucil.db` (otomatis bila backend pertama kali jalan). Setelah clone
atau pull besar, jalankan dari root repo:

```powershell
python -m venv backend/.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
if (-not (Test-Path backend/.env)) { Copy-Item backend\.env.example backend\.env }
npm install
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1

Di luar Windows, jalankan dua terminal manual seperti langkah 1–2 di atas.
Buka aplikasi lewat `http://localhost:3000` **persis** (bukan `127.0.0.1`):
URL callback CAS terdaftar untuk host `localhost`, jadi login lewat
`127.0.0.1:3000` akan tampak gagal. Bila jendela SSO error / login gagal:
cek dulu `http://localhost:8000/api/health` — bila tidak menjawab, backend
belum jalan atau dependensinya belum terpasang (ulangi `pip install` di
atas, lalu cek `backend/logs/backend-service.log`). Seusai pull, bila
frontend berperilaku aneh, hapus folder `.next` lalu `npm run dev` lagi.

### Mode CAS (default)

`AUTH_MODE=cas` dan `NEXT_PUBLIC_AUTH_MODE=cas`.

Alur utama (login di dalam STucil):

1. Pengguna mengisi username/password SSO UI di halaman **/login**.
2. Frontend mengirim kredensial ke `POST /api/auth/sso/login` (same-origin,
   lewat rewrite Next.js).
3. Backend mengambil form login CAS, mengirim kredensial sekali, menangkap
   `ticket`, lalu memvalidasinya **sekali** ke `serviceValidate` memakai
   service URL yang sama. Halaman perantara CAS (misalnya peringatan password
   akan kedaluwarsa) juga didukung: ticket diambil dari tautan/redirect di
   halaman tersebut.
4. Backend membuat sesi JWT HttpOnly dan mengembalikan profil pengguna.
   Password hanya hidup di memori selama satu request dan tidak pernah ditulis
   ke log, database, maupun cookie.

Bila SSO UI meminta captcha/verifikasi browser, backend membalas
`sso_browser_required` dan halaman login menawarkan **BUKA JENDELA SSO**.
Jendela popup menyelesaikan login di `sso.ui.ac.id`, lalu kembali ke
`/login/sso-complete`; halaman itu memberi tahu jendela induk, menutup diri,
dan sesi langsung diperbarui tanpa reload penuh.

Daftarkan/whitelist service URL berikut di sisi SSO UI:

```

https://<domain-frontend>/api/auth/cas/callback

````

> **Produksi wajib HTTPS.** Username/password melewati backend, jadi
> `PUBLIC_APP_URL` dan `CAS_URL` harus `https://`. Backend menolak start bila
> `ENVIRONMENT=production` dan salah satunya masih HTTP.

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
````

- Username contoh: `budi.santoso`.
- Password apa pun yang tidak kosong.
- Profil (nama, username, NPM, fakultas, prodi) disimulasikan.
- NPM mock deterministik berformat `2406xxxxxx`.
- Halaman login menampilkan peringatan besar bahwa mode mock aktif.

## Database, Gym & Tugas

Database hanya diakses backend Python melalui SQLAlchemy. Frontend tidak
memiliki kredensial database dan hanya memakai REST API.

- Development: `DATABASE_URL=sqlite:///./data/stucil.db` (default). File dibuat
  otomatis di `data/` dan diabaikan Git.
- Produksi: isi `DATABASE_URL` PostgreSQL/Supabase, misalnya
  `postgresql://postgres:PASSWORD@db.PROJECT.supabase.co:5432/postgres`.
  Format `postgres://` dan `postgresql://` otomatis dinormalisasi ke driver
  `psycopg`.
- Tabel dibuat otomatis saat startup (`DATABASE_AUTO_CREATE=true`) atau manual:
  `python -m backend.db init`.
- Produksi menolak start bila `DATABASE_URL` masih SQLite.

Tabel `gym_attempts` menyimpan satu baris per sesi latihan yang selesai:
`username` (klaim `sub` JWT SSO), NPM bila tersedia, set, jumlah soal
dijawab/benar/dilewati, durasi, tanggal lokal sesuai `GYM_TIMEZONE` (default
WIB), dan waktu selesai UTC.

Definisi metrik:

- **MINGGU INI**: jumlah soal yang dijawab pada Senin–Minggu berjalan (WIB).
- **AKURASI**: `jawaban benar / soal dijawab`; soal yang dilewati tidak
  dihitung.
- **STREAK**: jumlah hari berturut-turut dengan minimal satu sesi. Streak masih
  dianggap hidup bila aktivitas terakhir kemarin.

Endpoint:

- `GET /api/gym/summary` — ringkasan user yang sedang login.
- `POST /api/gym/attempts` — simpan hasil satu sesi latihan.

Keduanya memerlukan cookie sesi; tanpa sesi mengembalikan `401`.

### Tugas

Tabel `tasks` menyimpan tugas per akun SSO. Kolom `user_id` berisi username
dari klaim `sub` JWT; `status` hanya `BELUM`, `PROSES`, atau `SELESAI`;
`source` bernilai `manual` atau `scele`; `external_id` disiapkan untuk
sinkronisasi SCELE; dan `badge_info` dapat menampung nilai/progres. Deadline
disimpan sebagai tanggal lokal sesuai `GYM_TIMEZONE`, sehingga badge `H-3`,
`HARI INI`, atau `TERLAMBAT` konsisten di semua perangkat.

Endpoint:

- `GET /api/tasks?matkul=PSD` — daftar tugas milik user, opsional per matkul.
- `POST /api/tasks` — buat tugas manual (status awal `BELUM`, source `manual`).
- `PATCH /api/tasks/{id}` — ubah status atau detail tugas milik user.
- `DELETE /api/tasks/{id}` — hapus tugas milik user.

Kolom papan ditentukan dari deadline: tugas yang deadline-nya sudah lewat
(selain yang ditandai selesai lebih awal) selalu tampil di kolom `SELESAI`,
sedangkan `BELUM`/`PROSES` hanya untuk tugas yang belum lewat deadline.
Tombol **KERJAKAN** memindahkan tugas dari `BELUM` ke `PROSES`, dan **TANDAI
SELESAI** menyelesaikannya manual. Untuk tugas SCELE, kolom `SELESAI`
dikelompokkan lagi menurut status pengumpulan dari SCELE saat sync
(`submission_status`): `on_time` (tepat waktu), `late` (terlambat), atau
`unsubmitted` (belum dikumpulkan). Tugas manual lewat deadline tampil di
kolom `SELESAI` tanpa sub-label tersebut.

Semua endpoint memerlukan cookie sesi dan hanya menyentuh baris milik user yang
sedang login. Halaman `/tugas` sengaja dapat dibuka tanpa login untuk menampilkan
papan kosong; tombol tambah tugas akan mengarahkan ke `/login`.

### Jadwal Kuliah

Tabel `course_schedules` menyimpan jadwal per akun SSO. Baris SLCM bersifat
pola mingguan berulang (`scheduled_date` NULL) sehingga tampil pada minggu
mana pun yang dibuka. Jadwal manual baru wajib membawa `scheduledDate`
(tanggal kejadian sebenarnya, harus sesuai `dayOfWeek`) dan hanya tampil pada
minggu tanggal tersebut — misalnya jadwal quiz yang dibuat dari tab Minggu Ini
tidak akan muncul di Minggu Lalu atau Minggu Depan. Jadwal manual lama yang
`scheduled_date`-nya NULL tetap diperlakukan sebagai jadwal berulang. Navigasi
minggu di `/kalender` dapat digeser bebas (`<` / `>`), bukan hanya tiga tab di
sekitar minggu berjalan.

Endpoint:

- `GET /api/jadwal` — daftar jadwal milik user (termasuk `scheduledDate`; kosongkan/null untuk yang berulang).
- `POST /api/jadwal` — buat jadwal manual spesifik satu minggu (`scheduledDate` dikirim UI dari minggu yang dibuka; bila tidak dikirim, server memakai minggu berjalan).
- `PATCH /api/jadwal/{id}` — ubah jadwal; mengganti hari pada jadwal spesifik hanya menggeser tanggal dalam minggu yang sama.
- `DELETE /api/jadwal/{id}` — hapus jadwal milik user.
- `POST /api/jadwal/sync-slcm` — tarik jadwal berulang dari SLCM UI (baris manual tidak disentuh).

### Materi Dosen / Asdos

Tabel `materi_items` mencerminkan materi SCELE per akun SSO. Tombol **SYNC
SCELE** di `/materi` login ke SCELE (password dipakai sekali, tidak disimpan),
mengambil course yang sedang berjalan lewat AJAX Moodle
`core_course_get_enrolled_courses_by_timeline_classification` (cadangan:
tautan course di dashboard), lalu membaca halaman `course/view.php` tiap
course. Aktivitas File, URL, Folder (dijabarkan per berkas), Page, dan Book
disimpan beserta section-nya; forum, kuis, assignment, dan label dilewati.

- `role` (`DOSEN`/`ASDOS`) dan `kind` (`SLIDE`, `DOKUMEN`, `REKAMAN`,
  `LATIHAN`, `LINK`, `HALAMAN`) ditebak dari nama section, judul, dan tipe
  berkas.
- Sync ulang memperbarui materi tanpa mereset penanda `done`, dan menghapus
  materi yang sudah hilang dari course yang berhasil dibaca. Course yang gagal
  dibaca dilaporkan dan materinya dibiarkan.
- Tautan mengarah ke SCELE, jadi pengguna perlu login SCELE di browser untuk
  membukanya. Berkas tidak diunduh ke server STucil.
- Sync bisa lebih dari 30 detik, jadi `experimental.proxyTimeout` di
  `next.config.ts` dinaikkan ke 120 detik.

Endpoint:

- `GET /api/materi?matkul=...` — daftar materi milik user.
- `GET /api/materi/sync-scele` — mode sync (live/mock/fallback).
- `POST /api/materi/sync-scele` — tarik seluruh materi dari SCELE.
- `PATCH /api/materi/{id}` — `{ "done": true }` menandai sudah dipelajari.
- `GET /api/materi/links` — link kursus SCELE per matkul milik akun + saran dari hasil sync
- `POST /api/materi/links`, `PUT /api/materi/links/{id}` — `{ "matkul": "...", "url": "https://..." }` (hanya http/https)
- `DELETE /api/materi/links/{id}`
- `POST /api/materi/import` — `{ "ids": [..], "password": "..." }` (maks. 10)
  mengunduh materi terpilih dari SCELE lalu menyimpannya sebagai source
  `origin="scele"` di Source Terdahulu (tab **DARI SCELE**). Hanya berkas
  PDF/DOCX/PPT/ZIP/TEKS (maks. 25 MB) dan halaman (disimpan sebagai TEKS).
  Matkul dicocokkan ke matkul Catatan/Source (nama atau alias, mis.
  "Pengantar Sistem Digital" → PSD); bila tidak ada, matkul baru dibuat.
  Hanya berkas yang dipilih yang diunduh, jadi penyimpanan tidak membengkak.

## Environment Variables

### Frontend (Vercel)

| Variable                | Contoh                              | Keterangan                                                                       |
| ----------------------- | ----------------------------------- | -------------------------------------------------------------------------------- |
| `NEXT_PUBLIC_API_URL`   | `/api`                              | Base URL REST dari browser. Biarkan `/api` agar lewat rewrite.                   |
| `NEXT_PUBLIC_AUTH_MODE` | `cas`                               | Build-time; harus sama dengan `AUTH_MODE` backend. `mock` hanya untuk dev.       |
| `BACKEND_URL`           | `https://stucil-api.up.railway.app` | Target rewrite server Next.js. Jangan diekspos ke client.                        |
| `OPENROUTER_API_KEY`    | `sk-or-v1-...`                      | API key OpenRouter untuk fitur Baca PDF, Chat Panda, Rangkum, dan Buat Soal Gym. |
| `AI_MODEL`              | `openai/gpt-4o-mini`                | Opsional; model OpenRouter yang dipakai (bisa `openrouter/free` untuk gratis).   |

### Backend (Railway/Render/Fly.io)

| Variable               | Contoh                      | Keterangan                                                           |
| ---------------------- | --------------------------- | -------------------------------------------------------------------- |
| `AUTH_MODE`            | `cas`                       | Default `cas`. `mock` hanya untuk dev dan ditolak di produksi.       |
| `SESSION_SECRET`       | string acak ≥ 32 karakter   | Wajib untuk produksi.                                                |
| `PUBLIC_APP_URL`       | `https://stucil.vercel.app` | Origin frontend, dipakai untuk service URL CAS.                      |
| `CAS_URL`              | `https://sso.ui.ac.id/cas2` | Base URL CAS UI.                                                     |
| `CAS_VERSION`          | `2.0`                       | Sesuai referensi.                                                    |
| `CAS_SERVICE_URL`      | opsional                    | Override service URL callback.                                       |
| `CAS_RENEW`            | `false`                     | `true` memaksa SSO UI meminta login ulang saat pengujian.            |
| `COOKIE_SECURE`        | `true`                      | Otomatis true bila `PUBLIC_APP_URL` HTTPS.                           |
| `CORS_ORIGINS`         | `https://stucil.vercel.app` | Hanya perlu bila backend dipanggil langsung.                         |
| `DATABASE_URL`         | `postgresql://...`          | Wajib PostgreSQL/Supabase di produksi. Default lokal SQLite.         |
| `DATABASE_AUTO_CREATE` | `true`                      | Buat tabel yang belum ada saat startup.                              |
| `GYM_TIMEZONE`         | `Asia/Jakarta`              | Zona waktu batas minggu/streak Gym dan hitung mundur deadline Tugas. |
| `ENVIRONMENT`          | `production`                | Mengaktifkan validasi secret dan database.                           |

Salin `backend/.env.example` dan `.env.example` sebagai titik awal.

## Deployment

### Vercel (frontend)

1. Import repo. **Framework Preset wajib `Next.js`** — bila tertinggal di
   `Other`, Vercel hanya mempublikasikan isi `public/` dan semua route
   (termasuk `/`) dibalas 404 `NOT_FOUND` meski deployment berstatus Ready.
2. Root Directory: root repo. Build/Output/Install Command: biarkan default
   (`next build`, `.next`, `npm install`).
3. Set Environment Variables: `BACKEND_URL=https://<domain-backend>`,
   `NEXT_PUBLIC_API_URL=/api`, dan `NEXT_PUBLIC_AUTH_MODE=cas`.
4. Deploy. `BACKEND_URL` dibaca saat build oleh `next.config.ts`, jadi setiap
   kali nilainya berubah lakukan Redeploy tanpa build cache.

Tanpa `BACKEND_URL`, rewrite `/api/*` menuju `http://localhost:8000` dan Vercel
membalas `404 DNS_HOSTNAME_RESOLVED_PRIVATE`; login SSO lalu gagal walau
frontend sudah tampil normal.

### Railway (backend) + Supabase (PostgreSQL)

Railway Free tidak memerlukan kartu kredit: $5 usage/bulan, 1 vCPU dan 0,5 GB
RAM per service, dan service tidur setelah 5–10 menit idle lalu bangun saat
request berikutnya.

1. Buat project di Supabase (region Singapore), buka **Connect** dan salin
   **Session pooler** URI (IPv4, port `5432`), contoh
   `postgresql://postgres.PROJECT:PASSWORD@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres`.
   Hindari "Direct connection" yang di free tier umumnya hanya IPv6.
   `DATABASE_URL` wajib PostgreSQL saat `ENVIRONMENT=production`.
2. Railway → **New Project** → **Deploy from GitHub repo** → pilih repo ini.
   Railway memakai `Dockerfile` di root repo dan membaca `railway.json`.
3. Di tab **Variables**, isi:
   - `DATABASE_URL` = URI Supabase di atas.
   - `SESSION_SECRET` =
     `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - `ENVIRONMENT=production`, `AUTH_MODE=cas`.
   - `PUBLIC_APP_URL=https://<domain-frontend>`.
   - `CAS_URL=https://sso.ui.ac.id/cas2`, `CAS_VERSION=2.0`.
   - `COOKIE_SECURE=true`, `CORS_ORIGINS=https://<domain-frontend>`.
   - `SCELE_MODE=live`, `SLCM_MODE=live`, `GYM_TIMEZONE=Asia/Jakarta`.
   - `DATABASE_AUTO_CREATE=true`.
4. Settings → Networking → **Generate Domain**.
5. Cek `https://<service>.up.railway.app/api/health` harus mengembalikan
   `{"status":"ok","mode":"cas"}`, dan `/docs` bisa dibuka.
6. Isi `BACKEND_URL` di Vercel dengan URL Railway tersebut, lalu Redeploy.
7. Daftarkan/whitelist service URL CAS di sisi SSO UI:
   `https://<domain-frontend>/api/auth/cas/callback`.

Backend harus dijalankan dari **root repo** (bukan `backend/`) karena kode
memakai import `backend.*`. Image Docker sudah menangani ini.

#### Troubleshooting database di Railway

Service crash berulang saat startup hampir selalu berarti `DATABASE_URL` gagal
dihubungi. Sejak perbaikan ini, service tetap hidup walau database gagal dan
statusnya bisa dilihat tanpa membuka log:

- `GET /api/health` → `{"status":"ok","mode":"cas","database":"ok"}`; nilai
  `database` menjadi `error` bila koneksi gagal.
- `GET /api/health/db` → `200` bila sehat, `503` berisi detail error dan
  petunjuk perbaikannya.

Uji connection string yang sama dari laptop sebelum redeploy:

```powershell
$env:DATABASE_URL = "postgresql://..."
backend\.venv\Scripts\python.exe -m backend.db check
```

Penyebab umum: memakai **Direct connection** (IPv6-only) alih-alih **Session
pooler** (IPv4, port 5432), password mengandung karakter khusus yang belum
di-URL-encode, nilai ditempel dengan tanda kutip/awalan `DATABASE_URL=`, atau
kehilangan awalan `postgresql://`. Isi kolom value di Railway hanya dengan
URL-nya, contoh:

```
postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

### Host lain

Render (beberapa akun diminta verifikasi kartu), Fly.io, dsb. bisa dipakai
dengan setelan yang sama: build `pip install -r backend/requirements.txt`,
start `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, lalu isi env
seperti daftar di langkah Railway.

## Keamanan

- Password tidak disimpan di database, cookie, localStorage, atau log.
- Sesi memakai JWT HS256 di cookie `HttpOnly`, `SameSite=Lax`, dan `Secure`
  pada HTTPS.
- `returnTo` divalidasi agar tidak menjadi open redirect.
- State CAS disimpan di cookie HttpOnly berumur pendek dan diverifikasi saat
  callback.
- Endpoint `/api/auth/*` dan `/api/gym/*` mengirim `Cache-Control: no-store`.
- Untuk produksi, tetap tambahkan rate limiting di platform/reverse proxy dan
  rotasi `SESSION_SECRET` secara berkala.

## Tes

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
npm run lint
npm run build
```
