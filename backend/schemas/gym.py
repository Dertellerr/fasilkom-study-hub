"""Kontrak JSON untuk fitur Soal / Gym."""

from __future__ import annotations

from datetime import date, datetime, timezone

from pydantic import Field, model_validator

from backend.schemas.auth import ApiModel


def accuracy_percent(correct: int, answered: int) -> int:
    """Persentase jawaban benar, dibulatkan setengah ke atas seperti UI.

    Memakai aritmetika bilangan bulat agar tidak terkena banker's rounding
    Python dan tetap sama dengan ``Math.round`` di frontend.
    """

    if answered <= 0:
        return 0
    return (correct * 200 + answered) // (2 * answered)


class GymAttemptCreate(ApiModel):
    """Hasil satu sesi latihan yang dikirim frontend setelah selesai."""

    set_slug: str = Field(
        min_length=1,
        max_length=80,
        pattern=r"^[a-z0-9][a-z0-9-]*$",
    )
    set_title: str = Field(min_length=1, max_length=200)
    matkul: str | None = Field(default=None, max_length=120)

    total_questions: int = Field(ge=1, le=500)
    answered_questions: int = Field(ge=0, le=500)
    correct_answers: int = Field(ge=0, le=500)
    skipped_questions: int = Field(ge=0, le=500)
    duration_seconds: int = Field(default=0, ge=0, le=86_400)

    @model_validator(mode="after")
    def validate_counts(self) -> "GymAttemptCreate":
        if self.answered_questions + self.skipped_questions > self.total_questions:
            raise ValueError(
                "Jumlah soal yang dijawab dan dilewati tidak boleh melebihi total soal."
            )
        if self.correct_answers > self.answered_questions:
            raise ValueError(
                "Jumlah jawaban benar tidak boleh melebihi jumlah soal yang dijawab."
            )
        return self


class GymAttemptOut(ApiModel):
    id: int
    set_slug: str
    set_title: str
    matkul: str | None = None
    total_questions: int
    answered_questions: int
    correct_answers: int
    skipped_questions: int
    duration_seconds: int
    accuracy: int
    local_date: date
    completed_at: datetime

    @classmethod
    def from_attempt(cls, attempt: object) -> "GymAttemptOut":
        answered = int(getattr(attempt, "answered_questions"))
        correct = int(getattr(attempt, "correct_answers"))
        completed_at = getattr(attempt, "completed_at")
        if isinstance(completed_at, datetime) and completed_at.tzinfo is None:
            # SQLite tidak menyimpan offset waktu; nilai kita selalu UTC.
            completed_at = completed_at.replace(tzinfo=timezone.utc)

        return cls(
            id=int(getattr(attempt, "id")),
            set_slug=str(getattr(attempt, "set_slug")),
            set_title=str(getattr(attempt, "set_title")),
            matkul=getattr(attempt, "matkul"),
            total_questions=int(getattr(attempt, "total_questions")),
            answered_questions=answered,
            correct_answers=correct,
            skipped_questions=int(getattr(attempt, "skipped_questions")),
            duration_seconds=int(getattr(attempt, "duration_seconds")),
            accuracy=accuracy_percent(correct, answered),
            local_date=getattr(attempt, "local_date"),
            completed_at=completed_at,
        )


class GymWeekSummary(ApiModel):
    questions_answered: int = 0
    questions_correct: int = 0
    accuracy: int = 0
    attempts: int = 0


class GymSummary(ApiModel):
    week: GymWeekSummary
    streak_days: int = 0
    last_active_date: date | None = None
    recent_attempts: list[GymAttemptOut] = Field(default_factory=list)


class GymAttemptResult(ApiModel):
    ok: bool = True
    attempt: GymAttemptOut
