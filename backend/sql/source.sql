-- Skema Source Terdahulu + set soal Gym + sesi Chat Panda dari source (PostgreSQL / Supabase).
--
-- Sama dengan backend/models/source.py. Backend membuat tabel ini otomatis
-- saat DATABASE_AUTO_CREATE=true. Jalankan SETELAH catatan.sql karena
-- source_items memakai tabel mata kuliah catatan_matkul milik akun yang sama.
--
-- Isolasi per akun: setiap baris menyimpan `username` dari sesi SSO dan
-- backend selalu memfilter dengan username akun yang login.

BEGIN;

-- Source unggahan akun: metadata, teks materi, dan berkas asli.
CREATE TABLE IF NOT EXISTS source_items (
    id          SERIAL PRIMARY KEY,
    username    VARCHAR(120) NOT NULL,
    matkul_id   INTEGER      NOT NULL
                REFERENCES catatan_matkul (id) ON DELETE CASCADE,
    title       VARCHAR(120) NOT NULL,
    type        VARCHAR(8)   NOT NULL,
    access      VARCHAR(8)   NOT NULL DEFAULT 'PRIVAT',
    content     TEXT         NOT NULL DEFAULT '',   -- teks materi (ekstrak otomatis / tempelan)
    file_name   VARCHAR(200),
    file_mime   VARCHAR(120),
    file_size   INTEGER,
    file_data   BYTEA,                               -- berkas asli, maks. 25 MB (dicek backend)
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_source_items_type
        CHECK (type IN ('PDF', 'DOCX', 'PPT', 'ZIP', 'TEKS')),
    CONSTRAINT ck_source_items_access CHECK (access IN ('PRIVAT', 'PUBLIK'))
);
CREATE INDEX IF NOT EXISTS ix_source_items_username_matkul
    ON source_items (username, matkul_id);

-- Satu set soal Gym per source. Soal disimpan sebagai JSON:
-- [{topic, level, text, options[4], answer 0-3, hint, explanation}, ...]
CREATE TABLE IF NOT EXISTS source_gym_sets (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(120) NOT NULL,
    source_id       INTEGER      NOT NULL UNIQUE
                    REFERENCES source_items (id) ON DELETE CASCADE,
    title           VARCHAR(200) NOT NULL,
    level           VARCHAR(10)  NOT NULL DEFAULT 'CAMPURAN',
    origin          VARCHAR(8)   NOT NULL DEFAULT 'manual',  -- manual (impor) / ai
    questions_json  TEXT         NOT NULL,
    question_count  INTEGER      NOT NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_source_gym_sets_level
        CHECK (level IN ('MUDAH', 'MEDIUM', 'SULIT', 'CAMPURAN')),
    CONSTRAINT ck_source_gym_sets_origin CHECK (origin IN ('manual', 'ai'))
);
CREATE INDEX IF NOT EXISTS ix_source_gym_sets_username
    ON source_gym_sets (username);

-- Sesi Chat Panda per source: catatan baca AI (landasan jawaban) + riwayat
-- chat JSON [{role, content}], supaya tidak perlu membaca ulang tiap kembali.
CREATE TABLE IF NOT EXISTS source_chats (
    id             SERIAL PRIMARY KEY,
    username       VARCHAR(120) NOT NULL,
    source_id      INTEGER      NOT NULL UNIQUE
                   REFERENCES source_items (id) ON DELETE CASCADE,
    notes          TEXT         NOT NULL,
    messages_json  TEXT         NOT NULL DEFAULT '[]',
    read_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_source_chats_username
    ON source_chats (username);

-- Tutup akses REST anon Supabase; backend terhubung sebagai pemilik tabel.
ALTER TABLE source_items    ENABLE ROW LEVEL SECURITY;
ALTER TABLE source_gym_sets ENABLE ROW LEVEL SECURITY;
ALTER TABLE source_chats    ENABLE ROW LEVEL SECURITY;

COMMIT;
