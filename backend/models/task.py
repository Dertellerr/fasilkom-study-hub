"""Model database untuk papan Tugas.

``user_id`` berisi username SSO dari klaim ``sub`` JWT. Belum ada tabel user
numerik terpisah karena sesi hanya membawa profil dari CAS, sehingga username
adalah identitas yang stabil untuk mengelompokkan tugas per akun.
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

TASK_STATUSES = ("BELUM", "PROSES", "SELESAI")
TASK_SOURCES = ("manual", "scele")
# Status pengumpulan dari SCELE: dikumpulkan sebelum/sesuai tenggat, telat,
# atau belum dikumpulkan. Hanya terisi untuk tugas bersumber SCELE.
TASK_SUBMISSION_STATUSES = ("on_time", "late", "unsubmitted")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Task(Base):
    """Satu tugas milik seorang pengguna.

    ``deadline`` disimpan sebagai tanggal lokal agar badge hitung mundur
    (H-3, HARI INI, TERLAMBAT) konsisten dengan zona waktu aplikasi.
    ``source`` menandai asal tugas, sedangkan ``external_id`` (unik per akun
    dan source) mencegah assignment SCELE tersimpan dua kali saat sync ulang.
    """

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('BELUM', 'PROSES', 'SELESAI')",
            name="ck_tasks_status",
        ),
        CheckConstraint(
            "source IN ('manual', 'scele')",
            name="ck_tasks_source",
        ),
        CheckConstraint(
            "submission_status IS NULL OR submission_status IN "
            "('on_time', 'late', 'unsubmitted')",
            name="ck_tasks_submission_status",
        ),
        Index("ix_tasks_user_id_status", "user_id", "status"),
        Index("ix_tasks_user_id_matkul", "user_id", "matkul"),
        Index("ix_tasks_user_id_deadline", "user_id", "deadline"),
        # Satu assignment SCELE hanya boleh punya satu baris per akun. Tugas
        # manual punya external_id NULL sehingga tidak terpengaruh.
        UniqueConstraint(
            "user_id",
            "source",
            "external_id",
            name="uq_tasks_user_source_external",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(120), nullable=False)

    matkul: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    deadline: Mapped[date] = mapped_column(Date, nullable=False)

    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="BELUM",
    )
    source: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="manual",
    )
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    badge_info: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Diisi dari SCELE saat sync: on_time / late / unsubmitted. Null untuk
    # tugas manual dan tugas SCELE yang status submit-nya tidak diketahui.
    submission_status: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
