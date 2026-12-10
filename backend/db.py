"""Koneksi database SQLAlchemy dan inisialisasi skema.

Seluruh akses database berada di backend Python. Frontend Next.js hanya
memakai REST API, tidak pernah terhubung langsung ke database.

Default pengembangan memakai SQLite di ``data/stucil.db``. Untuk produksi,
isi ``DATABASE_URL`` dengan PostgreSQL/Supabase, misalnya::

    DATABASE_URL=postgresql://postgres:password@db.project.supabase.co:5432/postgres

Inisialisasi manual::

    python -m backend.db init
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.config import Settings, get_settings

logger = logging.getLogger("stucil.db")


class Base(DeclarativeBase):
    """Base deklaratif untuk semua model database STucil."""


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def normalize_database_url(url: str) -> str:
    """Samakan URL Postgres umum (Supabase/Heroku) dengan driver psycopg."""

    value = url.strip()
    if value.startswith("postgres://"):
        return "postgresql+psycopg://" + value[len("postgres://") :]
    if value.startswith("postgresql://"):
        return "postgresql+psycopg://" + value[len("postgresql://") :]
    return value


def _ensure_sqlite_directory(url: str) -> None:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return

    database = parsed.database
    if not database or database == ":memory:":
        return

    path = Path(database)
    if not path.is_absolute():
        # Path relatif pada URL SQLAlchemy dihitung dari working directory.
        path = Path.cwd() / path
    path.parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(settings: Settings) -> Engine:
    url = normalize_database_url(settings.database_url)
    kwargs: dict[str, object] = {"pool_pre_ping": True}

    if url.startswith("sqlite"):
        _ensure_sqlite_directory(url)
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in {"sqlite://", "sqlite:///:memory:"}:
            # Satu koneksi dipakai bersama agar tabel in-memory tidak hilang
            # antar-thread (TestClient menjalankan request di thread lain).
            kwargs["poolclass"] = StaticPool
    else:
        # Supabase/pooler bisa menutup koneksi idle; pre_ping + recycle aman.
        kwargs["pool_recycle"] = 300
        # Jangan menggantung lama bila database tidak terjangkau.
        kwargs["connect_args"] = {"connect_timeout": 10}

    return create_engine(url, **kwargs)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_db_engine(get_settings())
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


def ensure_schema_columns(engine: Engine) -> None:
    """Tambahkan kolom baru ke tabel lama yang sudah terlanjur dibuat.

    ``create_all`` hanya membuat tabel yang belum ada, jadi kolom yang
    ditambahkan pada rilis berikutnya (mis. ``tasks.submission_status``,
    ``course_schedules.scheduled_date``) harus dimigrasikan manual ke
    database lama.
    """

    inspector = inspect(engine)
    additions: list[tuple[str, str]] = []

    if inspector.has_table("tasks"):
        columns = {column["name"] for column in inspector.get_columns("tasks")}
        if "submission_status" not in columns:
            additions.append(
                (
                    "ALTER TABLE tasks ADD COLUMN submission_status VARCHAR(32)",
                    "tasks.submission_status",
                )
            )

    if inspector.has_table("course_schedules"):
        columns = {
            column["name"] for column in inspector.get_columns("course_schedules")
        }
        if "scheduled_date" not in columns:
            additions.append(
                (
                    "ALTER TABLE course_schedules ADD COLUMN scheduled_date DATE",
                    "course_schedules.scheduled_date",
                )
            )

    if inspector.has_table("source_items"):
        columns = {column["name"] for column in inspector.get_columns("source_items")}
        if "origin" not in columns:
            additions.append(
                (
                    "ALTER TABLE source_items ADD COLUMN origin VARCHAR(8) "
                    "NOT NULL DEFAULT 'upload'",
                    "source_items.origin",
                )
            )

    if inspector.has_table("materi_items"):
        columns = {column["name"] for column in inspector.get_columns("materi_items")}
        if "source_id" not in columns:
            additions.append(
                (
                    "ALTER TABLE materi_items ADD COLUMN source_id INTEGER",
                    "materi_items.source_id",
                )
            )

    if not additions:
        return

    with engine.begin() as connection:
        for statement, _label in additions:
            connection.execute(text(statement))
    for _statement, label in additions:
        logger.info("Kolom %s ditambahkan ke skema lama.", label)


def init_db() -> None:
    """Buat tabel yang belum ada. Aman dipanggil berulang kali."""

    # Import di dalam fungsi agar model terdaftar di Base.metadata tanpa
    # membuat circular import saat modul db pertama kali dimuat.
    from backend import models  # noqa: F401

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    logger.info(
        "Skema database siap: %s",
        engine.url.render_as_string(hide_password=True),
    )


def get_session() -> Generator[Session, None, None]:
    """Dependency FastAPI: satu session per request."""

    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def _connection_hint(exc: Exception, database_url: str) -> str | None:
    """Terjemahkan error driver menjadi petunjuk yang bisa ditindak."""

    lowered = " ".join(str(exc).split()).lower()
    hints: list[str] = []

    if "could not parse" in lowered:
        if '"' in database_url or "'" in database_url:
            hints.append("Hapus tanda kutip di awal/akhir DATABASE_URL.")
        if database_url.lower().startswith("database_url"):
            hints.append("Hapus awalan `DATABASE_URL=`; isi variabel hanya URL-nya.")
        if "://" not in database_url:
            hints.append(
                "Nilai harus dimulai dengan `postgresql://` (atau `postgres://`)."
            )
        if any(char in database_url for char in "\n\r\t"):
            hints.append("Hapus baris baru/tab di dalam nilai.")
        if "@" in database_url and database_url.count("@") > 1:
            hints.append(
                "Ada lebih dari satu `@`; URL-encode `@` di password menjadi `%40`."
            )
    if "could not translate host name" in lowered or "name or service not known" in lowered:
        hints.append(
            "Host database tidak dikenali; periksa ejaan host/region pada DATABASE_URL."
        )
    if "getaddrinfo" in lowered or "name resolution" in lowered or "failed to resolve" in lowered:
        hints.append(
            "Host database tidak bisa di-resolve; periksa ejaan host/region pada DATABASE_URL."
        )
    if "tenant or user not found" in lowered:
        hints.append(
            "Username pooler Supabase harus berbentuk `postgres.<project-ref>`."
        )
    if "password authentication failed" in lowered:
        hints.append(
            "Password salah; URL-encode karakter khusus (@, :, /, #, ?) "
            "atau reset password di Supabase."
        )
    if "network is unreachable" in lowered or "connection timed out" in lowered:
        hints.append(
            "Host tidak terjangkau; pakai Session pooler IPv4 (port 5432), "
            "bukan Direct connection yang IPv6-only."
        )
    if "prepared statement" in lowered or "bind message" in lowered:
        hints.append(
            "Pakai Session pooler (port 5432), bukan Transaction pooler (port 6543)."
        )
    if "could not parse" in lowered or "invalid dsn" in lowered:
        hints.append(
            "Format DATABASE_URL tidak valid; hapus tanda kutip, spasi, "
            "atau baris baru di sekitarnya."
        )
    if "ssl" in lowered:
        hints.append("Tambahkan `?sslmode=require` di akhir DATABASE_URL.")

    return " ".join(hints) if hints else None


def check_database(settings: Settings | None = None) -> tuple[bool, str | None]:
    """Tes koneksi database tanpa menghentikan service."""

    settings = settings or get_settings()
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:  # noqa: BLE001 - hasilnya diteruskan ke log/health
        detail = " ".join(str(exc).split())[:300] or "Koneksi database gagal."
        hint = _connection_hint(exc, settings.database_url)
        if hint:
            detail = f"{detail} | Petunjuk: {hint}"
        return False, detail


def _main() -> None:
    parser = argparse.ArgumentParser(description="Utilitas database STucil")
    parser.add_argument(
        "command",
        nargs="?",
        default="init",
        choices=["init", "check"],
        help="init = buat tabel yang belum ada (default), check = tes DATABASE_URL",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    if args.command == "check":
        ok, hint = check_database()
        if ok:
            print("Koneksi database OK.")
            return
        print(f"Koneksi database GAGAL: {hint}")
        raise SystemExit(1)

    init_db()
    print("Skema database siap.")


if __name__ == "__main__":
    _main()
