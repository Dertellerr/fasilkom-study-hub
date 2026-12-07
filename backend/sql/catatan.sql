-- Skema Catatan Kuliah untuk PostgreSQL / Supabase.
--
-- Sama dengan backend/models/catatan.py. Backend membuat tabel ini otomatis
-- saat DATABASE_AUTO_CREATE=true (default lokal, SQLite). Jalankan berkas ini
-- di SQL Editor Supabase bila tabel produksi dibuat manual.
--
-- Isolasi per akun: setiap baris menyimpan `username` (klaim `sub` sesi SSO,
-- mis. 'dimas.pamungkas'). Backend selalu memfilter dengan username akun yang
-- login, jadi akun A tidak bisa membaca atau mengubah data akun B.

BEGIN;

-- Mata kuliah milik akun. Akun baru otomatis mendapat 6 matkul bawaan.
CREATE TABLE IF NOT EXISTS catatan_matkul (
    id          SERIAL PRIMARY KEY,
    username    VARCHAR(120) NOT NULL,
    code        VARCHAR(40)  NOT NULL,           -- mis. 'kalkulus1'
    name        VARCHAR(60)  NOT NULL,           -- mis. 'KALKULUS 1'
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_catatan_matkul_username_code UNIQUE (username, code)
);
CREATE INDEX IF NOT EXISTS ix_catatan_matkul_username
    ON catatan_matkul (username);

-- Pertemuan per mata kuliah (1, 2, 3, ...).
CREATE TABLE IF NOT EXISTS catatan_pertemuan (
    id          SERIAL PRIMARY KEY,
    username    VARCHAR(120) NOT NULL,
    matkul_id   INTEGER      NOT NULL
                REFERENCES catatan_matkul (id) ON DELETE CASCADE,
    number      INTEGER      NOT NULL,
    title       VARCHAR(120),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_catatan_pertemuan_matkul_number UNIQUE (matkul_id, number),
    CONSTRAINT ck_catatan_pertemuan_number CHECK (number BETWEEN 1 AND 99)
);
CREATE INDEX IF NOT EXISTS ix_catatan_pertemuan_username
    ON catatan_pertemuan (username);

-- Item catatan di salah satu dari 4 kolom papan:
--   consider = CONSIDER, question = QUESTION,
--   paham    = MATERI DIPAHAMI, loss = MATERI LOSS
CREATE TABLE IF NOT EXISTS catatan_notes (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(120) NOT NULL,
    matkul_id     INTEGER      NOT NULL
                  REFERENCES catatan_matkul (id) ON DELETE CASCADE,
    pertemuan_id  INTEGER      NOT NULL
                  REFERENCES catatan_pertemuan (id) ON DELETE CASCADE,
    kind          VARCHAR(16)  NOT NULL,
    title         VARCHAR(140) NOT NULL DEFAULT '',
    body          TEXT         NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_catatan_notes_kind
        CHECK (kind IN ('consider', 'question', 'paham', 'loss'))
);
CREATE INDEX IF NOT EXISTS ix_catatan_notes_username_pertemuan
    ON catatan_notes (username, pertemuan_id);

-- Lampiran berkas / rekaman suara (maks. 10 MB per berkas, dicek backend).
CREATE TABLE IF NOT EXISTS catatan_attachments (
    id                SERIAL PRIMARY KEY,
    username          VARCHAR(120) NOT NULL,
    note_id           INTEGER      NOT NULL
                      REFERENCES catatan_notes (id) ON DELETE CASCADE,
    kind              VARCHAR(8)   NOT NULL,
    filename          VARCHAR(200) NOT NULL,
    mime              VARCHAR(120) NOT NULL,
    size              INTEGER      NOT NULL,
    duration_seconds  INTEGER,
    data              BYTEA        NOT NULL,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_catatan_attachments_kind CHECK (kind IN ('file', 'audio'))
);
CREATE INDEX IF NOT EXISTS ix_catatan_attachments_username_note
    ON catatan_attachments (username, note_id);

-- Sticky note (panel 1/4), tidak terikat mata kuliah.
CREATE TABLE IF NOT EXISTS catatan_stickies (
    id          SERIAL PRIMARY KEY,
    username    VARCHAR(120) NOT NULL,
    text        VARCHAR(280) NOT NULL,
    color       VARCHAR(7)   NOT NULL,           -- hex, mis. '#ffe08a'
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_catatan_stickies_username
    ON catatan_stickies (username);

-- Supabase membuka tabel schema public lewat REST API (anon key). RLS tanpa
-- policy menutup jalur itu; backend tetap bisa mengakses karena terhubung
-- sebagai pemilik tabel (role postgres), yang tidak terkena RLS.
ALTER TABLE catatan_matkul      ENABLE ROW LEVEL SECURITY;
ALTER TABLE catatan_pertemuan   ENABLE ROW LEVEL SECURITY;
ALTER TABLE catatan_notes       ENABLE ROW LEVEL SECURITY;
ALTER TABLE catatan_attachments ENABLE ROW LEVEL SECURITY;
ALTER TABLE catatan_stickies    ENABLE ROW LEVEL SECURITY;

COMMIT;
