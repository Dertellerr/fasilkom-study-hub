"""Model database untuk fitur Catatan Kuliah.

Sama seperti ``GymAttempt``, setiap baris menyimpan ``username`` dari klaim
``sub`` sesi SSO. Semua query di service selalu memfilter ``username`` sehingga
data satu akun tidak pernah terlihat atau bisa diubah oleh akun lain.

Struktur:
    catatan_matkul      mata kuliah milik akun (default + buatan sendiri)
    catatan_pertemuan   pertemuan per mata kuliah (1, 2, 3, ...)
    catatan_notes       item catatan di salah satu dari 4 kolom
    catatan_attachments lampiran berkas / rekaman suara sebuah catatan
    catatan_stickies    sticky note (tidak terikat mata kuliah)
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base

NOTE_KINDS = ("consider", "question", "paham", "loss")
ATTACHMENT_KINDS = ("file", "audio")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CatatanMatkul(Base):
    __tablename__ = "catatan_matkul"
    __table_args__ = (
        UniqueConstraint("username", "code", name="uq_catatan_matkul_username_code"),
        Index("ix_catatan_matkul_username", "username"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    # Kode stabil (mis. "kalkulus1") dipakai fitur lain, contohnya Gym yang
    # menambahkan catatan ke MATERI LOSS untuk matkul set latihannya.
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    pertemuan: Mapped[list[CatatanPertemuan]] = relationship(
        back_populates="matkul",
        cascade="all, delete-orphan",
        order_by="CatatanPertemuan.number",
    )


class CatatanPertemuan(Base):
    __tablename__ = "catatan_pertemuan"
    __table_args__ = (
        UniqueConstraint("matkul_id", "number", name="uq_catatan_pertemuan_matkul_number"),
        CheckConstraint("number BETWEEN 1 AND 99", name="ck_catatan_pertemuan_number"),
        Index("ix_catatan_pertemuan_username", "username"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    matkul_id: Mapped[int] = mapped_column(
        ForeignKey("catatan_matkul.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    matkul: Mapped[CatatanMatkul] = relationship(back_populates="pertemuan")


class CatatanNote(Base):
    __tablename__ = "catatan_notes"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('consider', 'question', 'paham', 'loss')",
            name="ck_catatan_notes_kind",
        ),
        Index("ix_catatan_notes_username_pertemuan", "username", "pertemuan_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    matkul_id: Mapped[int] = mapped_column(
        ForeignKey("catatan_matkul.id", ondelete="CASCADE"), nullable=False
    )
    pertemuan_id: Mapped[int] = mapped_column(
        ForeignKey("catatan_pertemuan.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    attachments: Mapped[list[CatatanAttachment]] = relationship(
        back_populates="note",
        cascade="all, delete-orphan",
        order_by="CatatanAttachment.id",
    )


class CatatanAttachment(Base):
    __tablename__ = "catatan_attachments"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('file', 'audio')", name="ck_catatan_attachments_kind"
        ),
        Index("ix_catatan_attachments_username_note", "username", "note_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    note_id: Mapped[int] = mapped_column(
        ForeignKey("catatan_notes.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    mime: Mapped[str] = mapped_column(String(120), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Isi berkas disimpan di database (bytea di PostgreSQL, BLOB di SQLite)
    # supaya ikut terisolasi per akun tanpa layanan penyimpanan tambahan.
    # deferred: daftar catatan tidak ikut memuat isi berkas; isi hanya dibaca
    # saat lampiran diunduh.
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    note: Mapped[CatatanNote] = relationship(back_populates="attachments")


class CatatanSticky(Base):
    __tablename__ = "catatan_stickies"
    __table_args__ = (Index("ix_catatan_stickies_username", "username"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    text: Mapped[str] = mapped_column(String(280), nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
