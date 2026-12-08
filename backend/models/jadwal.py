"""Model database untuk fitur Jadwal Kuliah.

Setiap baris terikat ke ``username`` dari klaim ``sub`` sesi SSO. Semua query di
service selalu memfilter username sehingga jadwal satu akun tidak dapat dibaca
atau diubah oleh akun lain.

``source`` menandai asal baris:

- ``slcm``   diambil dari SLCM UI (course-plan/me/schedule)
- ``manual`` ditambahkan sendiri oleh pengguna sebagai fallback/penyesuaian

``external_id`` (unik per akun dan source) membuat sinkronisasi ulang
idempoten: jadwal SLCM yang sama diperbarui, bukan digandakan.

``scheduled_date`` hanya terisi untuk jadwal manual baru: tanggal kejadian
yang sebenarnya, sehingga jadwal itu tampil sekali pada minggu tanggal
tersebut. Nilai NULL berarti pola mingguan berulang — dipakai SLCM dan
jadwal manual lama yang dibuat sebelum kolom ini ada.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base

SCHEDULE_SOURCES = ("manual", "slcm")
DAY_NAMES = {
    1: "Senin",
    2: "Selasa",
    3: "Rabu",
    4: "Kamis",
    5: "Jumat",
    6: "Sabtu",
    7: "Minggu",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ScheduleItem(Base):
    """Satu kelas dalam jadwal mingguan milik seorang pengguna."""

    __tablename__ = "course_schedules"
    __table_args__ = (
        CheckConstraint("source IN ('manual', 'slcm')", name="ck_schedules_source"),
        CheckConstraint(
            "day_of_week BETWEEN 1 AND 7",
            name="ck_schedules_day_of_week",
        ),
        Index("ix_schedules_username_day", "username", "day_of_week", "start_time"),
        Index("ix_schedules_username_date", "username", "scheduled_date"),
        Index("ix_schedules_username_term", "username", "term"),
        # Satu kelas SLCM hanya boleh punya satu baris per akun. Baris manual
        # memiliki external_id NULL sehingga tidak terpengaruh.
        UniqueConstraint(
            "username",
            "source",
            "external_id",
            name="uq_schedules_username_source_external",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)

    course_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    course_name: Mapped[str] = mapped_column(String(200), nullable=False)
    class_name: Mapped[str | None] = mapped_column(String(60), nullable=True)

    # 1 = Senin ... 7 = Minggu, sama dengan day_code SLCM.
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    # Tanggal kejadian untuk jadwal manual baru (sekali tampil). NULL =
    # berulang setiap minggu (SLCM dan manual lama).
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Disimpan "HH:MM" 24 jam agar mudah diurutkan dan tidak tergantung zona
    # waktu perangkat.
    start_time: Mapped[str] = mapped_column(String(5), nullable=False)
    end_time: Mapped[str] = mapped_column(String(5), nullable=False)

    room: Mapped[str | None] = mapped_column(String(120), nullable=True)
    lecturer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    term: Mapped[str | None] = mapped_column(String(40), nullable=True)

    source: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )


class ScheduleSyncState(Base):
    """Waktu sinkronisasi SLCM terakhir per akun.

    Disimpan terpisah dari baris jadwal supaya UI tetap bisa menampilkan status
    sync meskipun hasil SLCM sedang kosong.
    """

    __tablename__ = "schedule_sync_states"
    __table_args__ = (
        UniqueConstraint("username", name="uq_schedule_sync_states_username"),
        Index("ix_schedule_sync_states_username", "username"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    term: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )
