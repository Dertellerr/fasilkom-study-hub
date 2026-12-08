"""Kontrak JSON untuk fitur Jadwal Kuliah."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator

from backend.schemas.auth import ApiModel

ScheduleSource = Literal["manual", "slcm"]
SlcmMode = Literal["live", "mock", "fallback"]

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_TIME_INPUT_RE = re.compile(
    r"^(?P<hour>\d{1,2})[.:](?P<minute>\d{2})(?:[.:]\d{2})?$"
)


def normalize_time(value: object) -> object:
    """Terima "7.30", "07:30", atau "07:30:00" dan simpan "HH:MM"."""

    if not isinstance(value, str):
        return value

    text = value.strip()
    if not text:
        return text

    match = _TIME_INPUT_RE.match(text)
    if not match:
        return text

    hour = int(match.group("hour"))
    minute = int(match.group("minute"))
    if hour > 23 or minute > 59:
        return text
    return f"{hour:02d}:{minute:02d}"


def _aware(value: datetime) -> datetime:
    # SQLite tidak menyimpan offset waktu; nilai kita selalu UTC.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class ScheduleCreate(ApiModel):
    """Jadwal manual baru. Source ditentukan server."""

    course_code: str | None = Field(default=None, max_length=40)
    course_name: str = Field(min_length=1, max_length=200)
    class_name: str | None = Field(default=None, max_length=60)
    day_of_week: int = Field(ge=1, le=7)
    # Tanggal kejadian sebenarnya (format YYYY-MM-DD). Hari pada tanggal ini
    # harus sama dengan day_of_week. Jadwal manual baru selalu spesifik
    # satu minggu; tidak ada jadwal manual berulang dari API ini.
    # UI mengirim tanggal dari minggu yang sedang dibuka; bila field ini
    # tidak dikirim (mis. bundle frontend lama), service memakai minggu
    # berjalan agar request tidak gagal hanya karena tanggalnya absen.
    scheduled_date: date | None = None
    start_time: str
    end_time: str
    room: str | None = Field(default=None, max_length=120)
    lecturer: str | None = Field(default=None, max_length=200)
    term: str | None = Field(default=None, max_length=40)

    @field_validator("course_code", "class_name", "room", "lecturer", "term", mode="before")
    @classmethod
    def blank_optional_fields_are_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def normalize_time_field(cls, value: object) -> object:
        return normalize_time(value)

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time_format(cls, value: str) -> str:
        if not _TIME_RE.match(value):
            raise ValueError("Jam harus berformat HH:MM (24 jam).")
        return value

    @model_validator(mode="after")
    def validate_range(self) -> "ScheduleCreate":
        if self.end_time <= self.start_time:
            raise ValueError("Jam selesai harus setelah jam mulai.")
        if (
            self.scheduled_date is not None
            and self.scheduled_date.isoweekday() != self.day_of_week
        ):
            raise ValueError("Tanggal jadwal tidak sesuai dengan hari yang dipilih.")
        return self


class ScheduleUpdate(ApiModel):
    """Perubahan sebagian; field yang tidak dikirim tidak diubah."""

    course_code: str | None = Field(default=None, max_length=40)
    course_name: str | None = Field(default=None, min_length=1, max_length=200)
    class_name: str | None = Field(default=None, max_length=60)
    day_of_week: int | None = Field(default=None, ge=1, le=7)
    start_time: str | None = None
    end_time: str | None = None
    room: str | None = Field(default=None, max_length=120)
    lecturer: str | None = Field(default=None, max_length=200)
    term: str | None = Field(default=None, max_length=40)

    @field_validator(
        "course_code",
        "course_name",
        "class_name",
        "room",
        "lecturer",
        "term",
        mode="before",
    )
    @classmethod
    def blank_optional_fields_are_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def normalize_time_field(cls, value: object) -> object:
        return normalize_time(value)

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time_format(cls, value: str | None) -> str | None:
        if value is not None and not _TIME_RE.match(value):
            raise ValueError("Jam harus berformat HH:MM (24 jam).")
        return value

    @model_validator(mode="after")
    def validate_changes(self) -> "ScheduleUpdate":
        if not self.model_fields_set:
            raise ValueError("Tidak ada perubahan yang dikirim.")

        for field in (
            "course_name",
            "day_of_week",
            "start_time",
            "end_time",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Field {field} tidak boleh null.")

        if (
            self.start_time is not None
            and self.end_time is not None
            and self.end_time <= self.start_time
        ):
            raise ValueError("Jam selesai harus setelah jam mulai.")
        return self


class ScheduleOut(ApiModel):
    id: int
    course_code: str | None = None
    course_name: str
    class_name: str | None = None
    day_of_week: int
    # NULL untuk jadwal berulang (SLCM dan manual lama).
    scheduled_date: date | None = None
    start_time: str
    end_time: str
    room: str | None = None
    lecturer: str | None = None
    term: str | None = None
    source: ScheduleSource
    external_id: str | None = None
    last_synced_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, item: object) -> "ScheduleOut":
        created_at = _aware(getattr(item, "created_at"))
        updated_at = _aware(getattr(item, "updated_at"))
        last_synced_at = getattr(item, "last_synced_at", None)
        if isinstance(last_synced_at, datetime):
            last_synced_at = _aware(last_synced_at)

        return cls(
            id=int(getattr(item, "id")),
            course_code=getattr(item, "course_code", None),
            course_name=str(getattr(item, "course_name")),
            class_name=getattr(item, "class_name", None),
            day_of_week=int(getattr(item, "day_of_week")),
            scheduled_date=getattr(item, "scheduled_date", None),
            start_time=str(getattr(item, "start_time")),
            end_time=str(getattr(item, "end_time")),
            room=getattr(item, "room", None),
            lecturer=getattr(item, "lecturer", None),
            term=getattr(item, "term", None),
            source=getattr(item, "source"),
            external_id=getattr(item, "external_id", None),
            last_synced_at=last_synced_at,
            created_at=created_at,
            updated_at=updated_at,
        )


class ScheduleList(ApiModel):
    ok: bool = True
    schedules: list[ScheduleOut] = Field(default_factory=list)
    last_synced_at: datetime | None = None
    term: str | None = None
    mock: bool = False


class ScheduleResult(ApiModel):
    ok: bool = True
    schedule: ScheduleOut


class ScheduleDeleteResult(ApiModel):
    ok: bool = True
    deleted_id: int


class SlcmSyncRequest(ApiModel):
    """Kredensial SSO UI yang dipakai sekali untuk login ke SLCM.

    ``SecretStr`` mencegah password tercetak bila model di-repr atau di-log.
    Username opsional; default-nya username akun SSO yang sedang login.
    """

    username: str | None = Field(default=None, max_length=120)
    password: SecretStr | None = Field(default=None, max_length=256)

    @field_validator("username", "password", mode="before")
    @classmethod
    def blank_credentials_are_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class SlcmSyncInfo(ApiModel):
    ok: bool = True
    mode: SlcmMode
    requires_password: bool
    mock: bool = False


class ScheduleSyncResult(ApiModel):
    ok: bool = True
    created: int
    updated: int
    deleted: int = 0
    mock: bool = False
    term: str | None = None
    last_synced_at: datetime | None = None
    schedules: list[ScheduleOut] = Field(default_factory=list)
