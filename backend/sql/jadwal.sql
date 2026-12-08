-- Skema Jadwal Kuliah untuk PostgreSQL / Supabase.
--
-- Sama dengan backend/models/jadwal.py. Backend membuat tabel ini otomatis
-- saat DATABASE_AUTO_CREATE=true (default lokal, SQLite). Jalankan berkas ini
-- di SQL Editor Supabase bila tabel produksi dibuat manual.
--
-- Isolasi per akun: setiap baris menyimpan `username` (klaim `sub` sesi SSO,
-- mis. 'dimas.pamungkas'). Backend selalu memfilter dengan username akun yang
-- login, jadi akun A tidak bisa membaca atau mengubah jadwal akun B.

BEGIN;

CREATE TABLE IF NOT EXISTS course_schedules (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(120) NOT NULL,
    course_code     VARCHAR(40),
    course_name     VARCHAR(200) NOT NULL,
    class_name      VARCHAR(60),
    -- 1 = Senin ... 7 = Minggu (sama dengan day_code SLCM).
    day_of_week     INTEGER NOT NULL,
    -- Hanya terisi untuk jadwal manual baru (sekali tampil pada tanggal
    -- itu). NULL = berulang setiap minggu (SLCM dan manual lama).
    scheduled_date  DATE,
    start_time      VARCHAR(5) NOT NULL,          -- 'HH:MM' 24 jam
    end_time        VARCHAR(5) NOT NULL,          -- 'HH:MM' 24 jam
    room            VARCHAR(120),
    lecturer        VARCHAR(200),
    term            VARCHAR(40),
    -- 'slcm' = hasil sinkronisasi, 'manual' = ditambahkan pengguna.
    source          VARCHAR(16) NOT NULL DEFAULT 'manual',
    external_id     VARCHAR(200),
    last_synced_at  TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_schedules_source
        CHECK (source IN ('manual', 'slcm')),
    CONSTRAINT ck_schedules_day_of_week
        CHECK (day_of_week BETWEEN 1 AND 7),
    -- Satu kelas SLCM hanya boleh punya satu baris per akun. Baris manual
    -- memiliki external_id NULL sehingga tidak terpengaruh.
    CONSTRAINT uq_schedules_username_source_external
        UNIQUE (username, source, external_id)
);

CREATE INDEX IF NOT EXISTS ix_schedules_username_day
    ON course_schedules (username, day_of_week, start_time);
CREATE INDEX IF NOT EXISTS ix_schedules_username_term
    ON course_schedules (username, term);
CREATE INDEX IF NOT EXISTS ix_schedules_username_date
    ON course_schedules (username, scheduled_date);

-- Waktu sinkronisasi SLCM terakhir per akun. Disimpan terpisah agar UI tetap
-- bisa menampilkan status sync meskipun hasil SLCM sedang kosong.
CREATE TABLE IF NOT EXISTS schedule_sync_states (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(120) NOT NULL,
    term            VARCHAR(40),
    last_synced_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_schedule_sync_states_username UNIQUE (username)
);

CREATE INDEX IF NOT EXISTS ix_schedule_sync_states_username
    ON schedule_sync_states (username);

COMMIT;
