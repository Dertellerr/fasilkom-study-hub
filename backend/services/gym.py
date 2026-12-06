"""Logika bisnis fitur Soal / Gym.

Semua perhitungan dilakukan dari database, bukan dari nilai yang dikirim
frontend. Frontend hanya mengirim hasil satu sesi; backend menentukan tanggal
lokal, minggu berjalan, akurasi, dan streak.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.gym import GymAttempt
from backend.schemas.gym import (
    GymAttemptCreate,
    GymAttemptOut,
    GymSummary,
    GymWeekSummary,
    accuracy_percent,
)


def _utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def local_date_for(value: datetime, timezone_name: str) -> date:
    return _utc(value).astimezone(ZoneInfo(timezone_name)).date()


def week_start(today: date) -> date:
    """Senin sebagai awal minggu."""

    return today - timedelta(days=today.weekday())


def calculate_streak(active_dates: list[date], today: date) -> int:
    """Hitung hari berturut-turut yang berakhir hari ini atau kemarin.

    Streak masih dianggap hidup bila pengguna terakhir belajar kemarin, supaya
    angka tidak langsung menjadi nol sebelum hari ini selesai.
    """

    unique = sorted(set(active_dates), reverse=True)
    if not unique:
        return 0

    latest = unique[0]
    if latest == today:
        cursor = today
    elif latest == today - timedelta(days=1):
        cursor = latest
    else:
        return 0

    streak = 0
    for active in unique:
        if active == cursor:
            streak += 1
            cursor -= timedelta(days=1)
        elif active < cursor:
            break

    return streak


def record_attempt(
    session: Session,
    username: str,
    payload: GymAttemptCreate,
    *,
    npm: str | None = None,
    timezone_name: str,
    now: datetime | None = None,
) -> GymAttempt:
    completed_at = _utc(now)
    attempt = GymAttempt(
        username=username,
        npm=npm,
        set_slug=payload.set_slug,
        set_title=payload.set_title,
        matkul=payload.matkul,
        total_questions=payload.total_questions,
        answered_questions=payload.answered_questions,
        correct_answers=payload.correct_answers,
        skipped_questions=payload.skipped_questions,
        duration_seconds=payload.duration_seconds,
        local_date=local_date_for(completed_at, timezone_name),
        completed_at=completed_at,
    )

    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return attempt


def build_summary(
    session: Session,
    username: str,
    *,
    timezone_name: str,
    now: datetime | None = None,
) -> GymSummary:
    current = _utc(now)
    today = local_date_for(current, timezone_name)
    start = week_start(today)

    week_row = session.execute(
        select(
            func.coalesce(func.sum(GymAttempt.answered_questions), 0),
            func.coalesce(func.sum(GymAttempt.correct_answers), 0),
            func.count(GymAttempt.id),
        ).where(
            GymAttempt.username == username,
            GymAttempt.local_date >= start,
            GymAttempt.local_date <= today,
        )
    ).one()

    answered = int(week_row[0] or 0)
    correct = int(week_row[1] or 0)
    attempts = int(week_row[2] or 0)

    active_dates = list(
        session.execute(
            select(GymAttempt.local_date)
            .where(GymAttempt.username == username)
            .distinct()
            .order_by(GymAttempt.local_date.desc())
        )
        .scalars()
        .all()
    )

    recent = list(
        session.execute(
            select(GymAttempt)
            .where(GymAttempt.username == username)
            .order_by(GymAttempt.completed_at.desc(), GymAttempt.id.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )

    return GymSummary(
        week=GymWeekSummary(
            questions_answered=answered,
            questions_correct=correct,
            accuracy=accuracy_percent(correct, answered),
            attempts=attempts,
        ),
        streak_days=calculate_streak(active_dates, today),
        last_active_date=active_dates[0] if active_dates else None,
        recent_attempts=[GymAttemptOut.from_attempt(item) for item in recent],
    )
