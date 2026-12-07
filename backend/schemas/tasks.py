"""Kontrak JSON untuk fitur Tugas."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator

from backend.schemas.auth import ApiModel

TaskStatus = Literal["BELUM", "PROSES", "SELESAI"]
TaskSource = Literal["manual", "scele"]
# Status pengumpulan SCELE; null untuk tugas manual / yang tidak diketahui.
SubmissionStatus = Literal["on_time", "late", "unsubmitted"]
SceleMode = Literal["live", "mock", "fallback"]


class TaskCreate(ApiModel):
    """Tugas manual baru. Status awal dan source ditentukan server."""

    matkul: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    subtitle: str | None = Field(default=None, max_length=300)
    deadline: date

    @field_validator("subtitle", mode="before")
    @classmethod
    def blank_subtitle_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class TaskUpdate(ApiModel):
    """Perubahan sebagian pada tugas; field yang tidak dikirim tidak diubah."""

    matkul: str | None = Field(default=None, min_length=1, max_length=120)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    subtitle: str | None = Field(default=None, max_length=300)
    deadline: date | None = None
    status: TaskStatus | None = None
    badge_info: str | None = Field(default=None, max_length=120)

    @field_validator("subtitle", "badge_info", mode="before")
    @classmethod
    def blank_optional_fields_are_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_changes(self) -> "TaskUpdate":
        if not self.model_fields_set:
            raise ValueError("Tidak ada perubahan yang dikirim.")

        for field in ("matkul", "title", "deadline", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Field {field} tidak boleh null.")

        return self


class TaskOut(ApiModel):
    id: int
    matkul: str
    title: str
    subtitle: str | None = None
    deadline: date
    status: TaskStatus
    source: TaskSource
    external_id: str | None = None
    badge_info: str | None = None
    submission_status: SubmissionStatus | None = None
    days_left: int
    created_at: datetime

    @classmethod
    def from_task(cls, task: object, *, days_left: int) -> "TaskOut":
        created_at = getattr(task, "created_at")
        if isinstance(created_at, datetime) and created_at.tzinfo is None:
            # SQLite tidak menyimpan offset waktu; nilai kita selalu UTC.
            created_at = created_at.replace(tzinfo=timezone.utc)

        return cls(
            id=int(getattr(task, "id")),
            matkul=str(getattr(task, "matkul")),
            title=str(getattr(task, "title")),
            subtitle=getattr(task, "subtitle"),
            deadline=getattr(task, "deadline"),
            status=getattr(task, "status"),
            source=getattr(task, "source"),
            external_id=getattr(task, "external_id"),
            badge_info=getattr(task, "badge_info"),
            submission_status=getattr(task, "submission_status", None),
            days_left=days_left,
            created_at=created_at,
        )


class TaskList(ApiModel):
    ok: bool = True
    tasks: list[TaskOut] = Field(default_factory=list)


class TaskResult(ApiModel):
    ok: bool = True
    task: TaskOut


class TaskDeleteResult(ApiModel):
    ok: bool = True
    deleted_id: int


class SceleSyncRequest(ApiModel):
    """Kredensial SCELE yang dipakai sekali untuk satu sinkronisasi.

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


class SceleSyncInfo(ApiModel):
    """Info mode sync agar UI tahu apakah perlu meminta password."""

    ok: bool = True
    mode: SceleMode
    requires_password: bool
    mock: bool = False


class TaskSyncResult(ApiModel):
    ok: bool = True
    created: int
    updated: int
    mock: bool = False
    tasks: list[TaskOut] = Field(default_factory=list)
