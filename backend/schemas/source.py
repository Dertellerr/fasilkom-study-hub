"""Kontrak JSON untuk Source Terdahulu dan set soal Gym dari source."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field, field_validator, model_validator

from backend.schemas.auth import ApiModel

SourceType = Literal["PDF", "DOCX", "PPT", "ZIP", "TEKS"]
SourceAccess = Literal["PRIVAT", "PUBLIK"]
QuestionLevel = Literal["MUDAH", "MEDIUM", "SULIT"]
SetLevel = Literal["MUDAH", "MEDIUM", "SULIT", "CAMPURAN"]

MAX_CONTENT = 200_000


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class MatkulRef(ApiModel):
    id: int
    code: str
    name: str


# ---------- Source ----------


class SourceFile(ApiModel):
    name: str
    mime: str
    size: int


class SourceSetRef(ApiModel):
    slug: str
    title: str
    question_count: int
    origin: Literal["manual", "ai"]


class SourceOut(ApiModel):
    id: int
    title: str
    type: SourceType
    access: SourceAccess
    origin: Literal["upload", "scele"] = "upload"
    matkul: MatkulRef
    content: str
    file: SourceFile | None = None
    gym_set: SourceSetRef | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, item: object, *, with_content: bool = True) -> "SourceOut":
        matkul = getattr(item, "matkul")
        gym_set = getattr(item, "gym_set")
        file_name = getattr(item, "file_name")
        return cls(
            id=int(getattr(item, "id")),
            title=str(getattr(item, "title")),
            type=getattr(item, "type"),
            access=getattr(item, "access"),
            origin=getattr(item, "origin", None) or "upload",
            matkul=MatkulRef(id=matkul.id, code=matkul.code, name=matkul.name),
            content=str(getattr(item, "content")) if with_content else "",
            file=(
                SourceFile(
                    name=file_name,
                    mime=str(getattr(item, "file_mime")),
                    size=int(getattr(item, "file_size")),
                )
                if file_name
                else None
            ),
            gym_set=(
                SourceSetRef(
                    slug=gym_slug(int(getattr(item, "id"))),
                    title=gym_set.title,
                    question_count=gym_set.question_count,
                    origin=gym_set.origin,
                )
                if gym_set is not None
                else None
            ),
            created_at=_aware(getattr(item, "created_at")),
            updated_at=_aware(getattr(item, "updated_at")),
        )


class SourceList(ApiModel):
    sources: list[SourceOut]


class SourceCreate(ApiModel):
    title: str = Field(min_length=1, max_length=120)
    matkul_id: int = Field(ge=1)
    type: SourceType = "PDF"
    access: SourceAccess = "PRIVAT"
    content: str = Field(default="", max_length=MAX_CONTENT)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Judul wajib diisi.")
        return value


class SourceUpdate(ApiModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    matkul_id: int | None = Field(default=None, ge=1)
    access: SourceAccess | None = None
    content: str | None = Field(default=None, max_length=MAX_CONTENT)


# ---------- Set soal Gym ----------


def gym_slug(source_id: int) -> str:
    """Slug set soal di URL /gym/<slug> dan riwayat latihan Gym."""

    return f"source-{source_id}"


class GymQuestion(ApiModel):
    topic: str = Field(min_length=1, max_length=80)
    level: QuestionLevel
    text: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(min_length=4, max_length=4)
    answer: int = Field(ge=0, le=3)
    hint: str = Field(default="", max_length=500)
    explanation: str = Field(default="", max_length=3000)

    @field_validator("options")
    @classmethod
    def check_options(cls, value: list[str]) -> list[str]:
        cleaned = [o.strip() for o in value]
        if any(not o or len(o) > 500 for o in cleaned):
            raise ValueError("Setiap pilihan jawaban wajib diisi (maks. 500 karakter).")
        return cleaned


class GymSetSave(ApiModel):
    title: str | None = Field(default=None, max_length=200)
    level: SetLevel | None = None
    origin: Literal["manual", "ai"] = "manual"
    questions: list[GymQuestion] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def default_level(self) -> "GymSetSave":
        if self.level is None:
            levels = {q.level for q in self.questions}
            self.level = levels.pop() if len(levels) == 1 else "CAMPURAN"
        return self


class GymSetSummary(ApiModel):
    slug: str
    source_id: int
    source_title: str
    matkul: MatkulRef
    title: str
    level: SetLevel
    origin: Literal["manual", "ai"]
    question_count: int
    updated_at: datetime

    @classmethod
    def from_model(cls, gym_set: object) -> "GymSetSummary":
        source = getattr(gym_set, "source")
        matkul = source.matkul
        return cls(
            slug=gym_slug(source.id),
            source_id=source.id,
            source_title=source.title,
            matkul=MatkulRef(id=matkul.id, code=matkul.code, name=matkul.name),
            title=str(getattr(gym_set, "title")),
            level=getattr(gym_set, "level"),
            origin=getattr(gym_set, "origin"),
            question_count=int(getattr(gym_set, "question_count")),
            updated_at=_aware(getattr(gym_set, "updated_at")),
        )


class GymSetList(ApiModel):
    sets: list[GymSetSummary]


class GymSetOut(GymSetSummary):
    questions: list[GymQuestion]

    @classmethod
    def from_model(cls, gym_set: object) -> "GymSetOut":
        base = GymSetSummary.from_model(gym_set)
        questions = [
            GymQuestion.model_validate(q)
            for q in json.loads(str(getattr(gym_set, "questions_json")))
        ]
        return cls(**base.model_dump(), questions=questions)


# ---------- Sesi Chat Panda ----------

MAX_CHAT_NOTES = 40_000
MAX_CHAT_MESSAGES = 100


class ChatMessage(ApiModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class SourceChatSave(ApiModel):
    """``notes`` diisi saat AI selesai membaca (wajib untuk sesi baru);
    tanpa ``notes`` hanya riwayat chat yang diperbarui."""

    notes: str | None = Field(default=None, min_length=1, max_length=MAX_CHAT_NOTES)
    messages: list[ChatMessage] = Field(default_factory=list, max_length=MAX_CHAT_MESSAGES)


class SourceChatOut(ApiModel):
    notes: str
    messages: list[ChatMessage]
    read_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, chat: object) -> "SourceChatOut":
        return cls(
            notes=str(getattr(chat, "notes")),
            messages=[ChatMessage(**m) for m in json.loads(getattr(chat, "messages_json"))],
            read_at=_aware(getattr(chat, "read_at")),
            updated_at=_aware(getattr(chat, "updated_at")),
        )
