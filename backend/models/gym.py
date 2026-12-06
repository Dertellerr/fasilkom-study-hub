"""Model database untuk riwayat latihan Soal / Gym."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GymAttempt(Base):
    """Satu sesi latihan yang sudah diselesaikan seorang pengguna.

    ``username`` berasal dari klaim ``sub`` JWT sesi SSO, sehingga setiap akun
    SSO memiliki riwayatnya sendiri. ``local_date`` disimpan terpisah dalam
    zona waktu Gym agar perhitungan minggu dan streak konsisten di SQLite
    maupun PostgreSQL.
    """

    __tablename__ = "gym_attempts"
    __table_args__ = (
        Index("ix_gym_attempts_username_local_date", "username", "local_date"),
        Index("ix_gym_attempts_username_completed_at", "username", "completed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    npm: Mapped[str | None] = mapped_column(String(32), nullable=True)
    set_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    set_title: Mapped[str] = mapped_column(String(200), nullable=False)
    matkul: Mapped[str | None] = mapped_column(String(120), nullable=True)

    total_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    answered_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_answers: Mapped[int] = mapped_column(Integer, nullable=False)
    skipped_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
