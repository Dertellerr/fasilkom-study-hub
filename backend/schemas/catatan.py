"""Kontrak JSON untuk fitur Catatan Kuliah."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field, field_validator

from backend.schemas.auth import ApiModel

NoteKind = Literal["consider", "question", "paham", "loss"]
AttachmentKind = Literal["file", "audio"]

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _aware(value: datetime) -> datetime:
    # SQLite tidak menyimpan offset waktu; nilai kita selalu UTC.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


# ---------- Mata kuliah & pertemuan ----------


class PertemuanOut(ApiModel):
    id: int
    number: int
    title: str | None = None


class MatkulOut(ApiModel):
    id: int
    code: str
    name: str
    pertemuan: list[PertemuanOut] = Field(default_factory=list)

    @classmethod
    def from_model(cls, matkul: object) -> "MatkulOut":
        return cls(
            id=int(getattr(matkul, "id")),
            code=str(getattr(matkul, "code")),
            name=str(getattr(matkul, "name")),
            pertemuan=[
                PertemuanOut(id=p.id, number=p.number, title=p.title)
                for p in getattr(matkul, "pertemuan")
            ],
        )


class MatkulList(ApiModel):
    matkul: list[MatkulOut]


class MatkulCreate(ApiModel):
    name: str = Field(min_length=1, max_length=60)


class PertemuanCreate(ApiModel):
    # Kosong = nomor berikutnya setelah pertemuan terakhir.
    number: int | None = Field(default=None, ge=1, le=99)
    title: str | None = Field(default=None, max_length=120)


# ---------- Item catatan ----------


class AttachmentOut(ApiModel):
    id: int
    kind: AttachmentKind
    filename: str
    mime: str
    size: int
    duration_seconds: int | None = None


class NoteOut(ApiModel):
    id: int
    matkul_id: int
    pertemuan_id: int
    kind: NoteKind
    title: str
    body: str
    attachments: list[AttachmentOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, note: object) -> "NoteOut":
        return cls(
            id=int(getattr(note, "id")),
            matkul_id=int(getattr(note, "matkul_id")),
            pertemuan_id=int(getattr(note, "pertemuan_id")),
            kind=getattr(note, "kind"),
            title=str(getattr(note, "title")),
            body=str(getattr(note, "body")),
            attachments=[
                AttachmentOut(
                    id=a.id,
                    kind=a.kind,
                    filename=a.filename,
                    mime=a.mime,
                    size=a.size,
                    duration_seconds=a.duration_seconds,
                )
                for a in getattr(note, "attachments")
            ],
            created_at=_aware(getattr(note, "created_at")),
            updated_at=_aware(getattr(note, "updated_at")),
        )


class NoteList(ApiModel):
    notes: list[NoteOut]


class NoteCreate(ApiModel):
    matkul_id: int = Field(ge=1)
    pertemuan_id: int = Field(ge=1)
    kind: NoteKind
    title: str = Field(default="", max_length=140)
    body: str = Field(default="", max_length=20_000)


class NoteUpdate(ApiModel):
    """Semua field opsional; yang tidak dikirim tidak berubah."""

    matkul_id: int | None = Field(default=None, ge=1)
    pertemuan_id: int | None = Field(default=None, ge=1)
    kind: NoteKind | None = None
    title: str | None = Field(default=None, max_length=140)
    body: str | None = Field(default=None, max_length=20_000)


# ---------- Sticky note ----------


class StickyOut(ApiModel):
    id: int
    text: str
    color: str
    created_at: datetime

    @classmethod
    def from_model(cls, sticky: object) -> "StickyOut":
        return cls(
            id=int(getattr(sticky, "id")),
            text=str(getattr(sticky, "text")),
            color=str(getattr(sticky, "color")),
            created_at=_aware(getattr(sticky, "created_at")),
        )


class StickyList(ApiModel):
    stickies: list[StickyOut]


class StickyCreate(ApiModel):
    text: str = Field(min_length=1, max_length=280)
    color: str = "#ffe08a"

    @field_validator("color")
    @classmethod
    def check_color(cls, value: str) -> str:
        if not _COLOR.match(value):
            raise ValueError("Warna harus berupa kode hex, mis. #ffe08a.")
        return value.lower()


class StickyUpdate(ApiModel):
    text: str | None = Field(default=None, min_length=1, max_length=280)
    color: str | None = None

    @field_validator("color")
    @classmethod
    def check_color(cls, value: str | None) -> str | None:
        if value is not None and not _COLOR.match(value):
            raise ValueError("Warna harus berupa kode hex, mis. #ffe08a.")
        return value.lower() if value else value


class OkResult(ApiModel):
    ok: bool = True
