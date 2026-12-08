"""Model database untuk Source Terdahulu dan set soal Gym dari source.

Sama seperti Catatan Kuliah, setiap baris menyimpan ``username`` dari sesi
SSO dan semua query di service selalu memfilter nilai itu. Mata kuliah
memakai tabel ``catatan_matkul`` milik akun yang sama, jadi daftar matkul
Source dan Catatan selalu sama.

Struktur:
    source_items    source unggahan akun (metadata, teks materi, berkas asli)
    source_gym_sets satu set soal Gym per source (soal disimpan sebagai JSON)
    source_chats    sesi Chat Panda per source: catatan baca AI + riwayat chat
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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base
from backend.models.catatan import CatatanMatkul

SOURCE_TYPES = ("PDF", "DOCX", "PPT", "ZIP", "TEKS")
SOURCE_ACCESS = ("PRIVAT", "PUBLIK")
# Asal source: diunggah pengguna, atau disalin dari materi SCELE (/materi).
SOURCE_ORIGINS = ("upload", "scele")
GYM_LEVELS = ("MUDAH", "MEDIUM", "SULIT", "CAMPURAN")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SourceItem(Base):
    __tablename__ = "source_items"
    __table_args__ = (
        CheckConstraint(
            "type IN ('PDF', 'DOCX', 'PPT', 'ZIP', 'TEKS')", name="ck_source_items_type"
        ),
        CheckConstraint(
            "access IN ('PRIVAT', 'PUBLIK')", name="ck_source_items_access"
        ),
        Index("ix_source_items_username_matkul", "username", "matkul_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    matkul_id: Mapped[int] = mapped_column(
        ForeignKey("catatan_matkul.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    type: Mapped[str] = mapped_column(String(8), nullable=False)
    access: Mapped[str] = mapped_column(String(8), nullable=False, default="PRIVAT")
    origin: Mapped[str] = mapped_column(
        String(8), nullable=False, default="upload", server_default="upload"
    )
    # Teks materi: hasil ekstrak otomatis dari berkas atau ditempel pengguna.
    # Dipakai halaman baca, Tanya AI, dan pembuat soal.
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    file_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    file_mime: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Isi berkas asli (bytea / BLOB). deferred: daftar source tidak ikut
    # memuat berkas; isi hanya dibaca saat diunduh.
    file_data: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True, deferred=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    matkul: Mapped[CatatanMatkul] = relationship()
    gym_set: Mapped[SourceGymSet | None] = relationship(
        back_populates="source", cascade="all, delete-orphan", uselist=False
    )
    chat: Mapped[SourceChat | None] = relationship(
        back_populates="source", cascade="all, delete-orphan", uselist=False
    )


class SourceGymSet(Base):
    __tablename__ = "source_gym_sets"
    __table_args__ = (
        CheckConstraint(
            "level IN ('MUDAH', 'MEDIUM', 'SULIT', 'CAMPURAN')",
            name="ck_source_gym_sets_level",
        ),
        CheckConstraint(
            "origin IN ('manual', 'ai')", name="ck_source_gym_sets_origin"
        ),
        Index("ix_source_gym_sets_username", "username"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    # Satu set per source; dibuat ulang = ditimpa.
    source_id: Mapped[int] = mapped_column(
        ForeignKey("source_items.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    level: Mapped[str] = mapped_column(String(10), nullable=False, default="CAMPURAN")
    origin: Mapped[str] = mapped_column(String(8), nullable=False, default="manual")
    # Daftar soal (JSON) sudah divalidasi skema Pydantic sebelum disimpan.
    questions_json: Mapped[str] = mapped_column(Text, nullable=False)
    question_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    source: Mapped[SourceItem] = relationship(back_populates="gym_set")


class SourceChat(Base):
    """Sesi Chat Panda: AI membaca source ini sekali (catatan baca), lalu
    catatan itu jadi landasan setiap jawaban. Disimpan supaya pengguna tidak
    perlu menekan MULAI CHAT PANDA lagi saat kembali ke halaman."""

    __tablename__ = "source_chats"
    __table_args__ = (Index("ix_source_chats_username", "username"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("source_items.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # Catatan hasil AI membaca berkas asli / teks materi.
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    # Riwayat chat (JSON [{role, content}]), sudah divalidasi skema Pydantic.
    messages_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    # Kapan materi terakhir dibaca; dibandingkan dengan updated_at source
    # untuk tahu apakah materi berubah setelah dibaca.
    read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    source: Mapped[SourceItem] = relationship(back_populates="chat")
