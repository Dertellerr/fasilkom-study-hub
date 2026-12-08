"""Kontrak JSON untuk Materi Dosen / Asdos (sinkron dari SCELE)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator

from backend.schemas.auth import ApiModel

MateriKind = Literal["SLIDE", "DOKUMEN", "REKAMAN", "LATIHAN", "LINK", "HALAMAN"]
MateriRole = Literal["DOSEN", "ASDOS"]


def _aware(value: datetime) -> datetime:
    # SQLite tidak menyimpan offset waktu; nilai kita selalu UTC.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class MateriOut(ApiModel):
    id: int
    course_id: int
    matkul: str
    section: str
    section_order: int
    position: int
    title: str
    kind: MateriKind
    role: MateriRole
    module: str
    file_type: str | None = None
    folder: str | None = None
    url: str
    done: bool
    source_id: int | None = None
    last_synced_at: datetime

    @classmethod
    def from_item(cls, item: object) -> "MateriOut":
        return cls(
            id=int(getattr(item, "id")),
            course_id=int(getattr(item, "course_id")),
            matkul=str(getattr(item, "matkul")),
            section=str(getattr(item, "section")),
            section_order=int(getattr(item, "section_order")),
            position=int(getattr(item, "position")),
            title=str(getattr(item, "title")),
            kind=getattr(item, "kind"),
            role=getattr(item, "role"),
            module=str(getattr(item, "module")),
            file_type=getattr(item, "file_type"),
            folder=getattr(item, "folder"),
            url=str(getattr(item, "url")),
            done=bool(getattr(item, "done")),
            source_id=getattr(item, "source_id", None),
            last_synced_at=_aware(getattr(item, "last_synced_at")),
        )


class MateriList(ApiModel):
    ok: bool = True
    items: list[MateriOut] = Field(default_factory=list)
    last_synced_at: datetime | None = None


class MateriUpdate(ApiModel):
    done: bool


class MateriResult(ApiModel):
    ok: bool = True
    item: MateriOut


class MateriImportRequest(ApiModel):
    """Materi yang disalin ke Source + kredensial SCELE sekali pakai."""

    ids: list[int] = Field(min_length=1, max_length=10)
    username: str | None = Field(default=None, max_length=120)
    password: SecretStr | None = Field(default=None, max_length=256)

    @field_validator("username", "password", mode="before")
    @classmethod
    def blank_credentials_are_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class MateriImportFailure(ApiModel):
    id: int
    title: str
    message: str


class MateriImportResult(ApiModel):
    ok: bool = True
    imported: list[MateriOut] = Field(default_factory=list)
    failed: list[MateriImportFailure] = Field(default_factory=list)
    mock: bool = False


class SceleLinkIn(ApiModel):
    """Link halaman kursus SCELE untuk satu mata kuliah."""

    matkul: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=1, max_length=500)

    @field_validator("matkul")
    @classmethod
    def clean_matkul(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Nama mata kuliah wajib diisi.")
        return cleaned

    @field_validator("url")
    @classmethod
    def http_url_only(cls, value: str) -> str:
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        # Hanya http(s): mencegah javascript:/data: masuk ke href.
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("URL harus diawali http:// atau https://.")
        return cleaned


class SceleLinkOut(ApiModel):
    id: int
    matkul: str
    url: str
    updated_at: datetime

    @classmethod
    def from_link(cls, link: object) -> "SceleLinkOut":
        return cls(
            id=int(getattr(link, "id")),
            matkul=str(getattr(link, "matkul")),
            url=str(getattr(link, "url")),
            updated_at=_aware(getattr(link, "updated_at")),
        )


class SceleLinkSuggestion(ApiModel):
    """Course SCELE yang ditemukan saat sync tapi belum disimpan sebagai link."""

    matkul: str
    url: str


class SceleLinkList(ApiModel):
    ok: bool = True
    links: list[SceleLinkOut] = Field(default_factory=list)
    suggestions: list[SceleLinkSuggestion] = Field(default_factory=list)


class SceleLinkResult(ApiModel):
    ok: bool = True
    link: SceleLinkOut


class MateriSyncResult(ApiModel):
    ok: bool = True
    created: int
    updated: int
    removed: int
    courses: int
    failed_courses: list[str] = Field(default_factory=list)
    mock: bool = False
    items: list[MateriOut] = Field(default_factory=list)
    last_synced_at: datetime | None = None
