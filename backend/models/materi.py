"""Model database untuk Materi Dosen / Asdos yang ditarik dari SCELE.

Tabel ini adalah cermin materi SCELE per akun SSO (``username`` = klaim
``sub`` JWT). Satu-satunya data milik pengguna adalah ``done`` (penanda sudah
dipelajari), yang dipertahankan saat sync ulang.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MateriItem(Base):
    __tablename__ = "materi_items"
    __table_args__ = (
        CheckConstraint("role IN ('DOSEN', 'ASDOS')", name="ck_materi_role"),
        CheckConstraint(
            "kind IN ('SLIDE', 'DOKUMEN', 'REKAMAN', 'LATIHAN', 'LINK', 'HALAMAN')",
            name="ck_materi_kind",
        ),
        Index("ix_materi_username_matkul", "username", "matkul"),
        UniqueConstraint(
            "username",
            "external_id",
            name="uq_materi_username_external",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)

    course_id: Mapped[int] = mapped_column(Integer, nullable=False)
    matkul: Mapped[str] = mapped_column(String(120), nullable=False)
    section: Mapped[str] = mapped_column(String(160), nullable=False)
    section_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str] = mapped_column(String(8), nullable=False)
    module: Mapped[str] = mapped_column(String(32), nullable=False)
    file_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    folder: Mapped[str | None] = mapped_column(String(200), nullable=True)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)

    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Source (sub SCELE di Source Terdahulu) hasil "simpan ke Source".
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
