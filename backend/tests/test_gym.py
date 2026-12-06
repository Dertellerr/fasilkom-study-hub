from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from backend.config import Settings, get_settings
from backend.db import Base, create_db_engine, get_engine
from backend.main import app
from backend.models.gym import GymAttempt
from backend.schemas.gym import accuracy_percent
from backend.services.gym import (
    build_summary,
    calculate_streak,
    local_date_for,
    week_start,
)

TZ = "Asia/Jakarta"

VALID_ATTEMPT = {
    "setSlug": "integral",
    "setTitle": "Latihan UTS: Integral",
    "matkul": "KALKULUS 1",
    "totalQuestions": 10,
    "answeredQuestions": 8,
    "correctAnswers": 6,
    "skippedQuestions": 2,
    "durationSeconds": 120,
}


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "auth_mode": "mock",
        "environment": "development",
        "session_secret": "x" * 48,
        "public_app_url": "http://localhost:3000",
    }
    values.update(overrides)
    return Settings(**values)


def _login(client: TestClient, username: str = "budi.santoso") -> None:
    response = client.post(
        "/api/auth/mock/login",
        json={"username": username, "password": "apa-saja"},
    )
    assert response.status_code == 200


@pytest.fixture()
def client():
    app.dependency_overrides[get_settings] = lambda: _settings()
    try:
        with TestClient(app) as test_client:
            with get_engine().begin() as connection:
                connection.execute(delete(GymAttempt))
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_gym_requires_login(client: TestClient) -> None:
    assert client.get("/api/gym/summary").status_code == 401
    assert (
        client.post("/api/gym/attempts", json=VALID_ATTEMPT).status_code == 401
    )


def test_summary_starts_empty_for_new_user(client: TestClient) -> None:
    _login(client)

    response = client.get("/api/gym/summary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["week"] == {
        "questionsAnswered": 0,
        "questionsCorrect": 0,
        "accuracy": 0,
        "attempts": 0,
    }
    assert payload["streakDays"] == 0
    assert payload["lastActiveDate"] is None
    assert payload["recentAttempts"] == []


def test_record_attempt_updates_summary(client: TestClient) -> None:
    _login(client)

    response = client.post("/api/gym/attempts", json=VALID_ATTEMPT)

    assert response.status_code == 201
    attempt = response.json()["attempt"]
    assert attempt["setSlug"] == "integral"
    assert attempt["accuracy"] == 75
    assert attempt["answeredQuestions"] == 8
    assert attempt["correctAnswers"] == 6

    summary = client.get("/api/gym/summary").json()
    assert summary["week"] == {
        "questionsAnswered": 8,
        "questionsCorrect": 6,
        "accuracy": 75,
        "attempts": 1,
    }
    assert summary["streakDays"] == 1
    expected_today = datetime.now(ZoneInfo(TZ)).date().isoformat()
    assert summary["lastActiveDate"] == expected_today
    assert len(summary["recentAttempts"]) == 1
    assert summary["recentAttempts"][0]["id"] == attempt["id"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"correctAnswers": 9},
        {"answeredQuestions": 9, "skippedQuestions": 2},
        {"totalQuestions": 0},
    ],
)
def test_attempt_counts_are_validated(
    client: TestClient,
    overrides: dict[str, int],
) -> None:
    _login(client)
    payload = {**VALID_ATTEMPT, **overrides}

    response = client.post("/api/gym/attempts", json=payload)

    assert response.status_code == 422


def test_attempts_are_scoped_per_sso_account(client: TestClient) -> None:
    _login(client, "budi.santoso")
    assert client.post("/api/gym/attempts", json=VALID_ATTEMPT).status_code == 201

    client.post("/api/auth/logout")
    _login(client, "siti.rahma")

    summary = client.get("/api/gym/summary").json()
    assert summary["week"]["questionsAnswered"] == 0
    assert summary["recentAttempts"] == []


def test_week_window_and_accuracy_are_computed_from_database() -> None:
    settings = _settings(database_url="sqlite://")
    engine = create_db_engine(settings)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    now = datetime(2026, 12, 6, 5, 0, tzinfo=timezone.utc)  # 12:00 WIB

    with session_factory() as session:
        def add(day: date, answered: int, correct: int, skipped: int = 0) -> None:
            session.add(
                GymAttempt(
                    username="budi.santoso",
                    set_slug="integral",
                    set_title="Latihan UTS: Integral",
                    matkul="KALKULUS 1",
                    total_questions=answered + skipped,
                    answered_questions=answered,
                    correct_answers=correct,
                    skipped_questions=skipped,
                    duration_seconds=60,
                    local_date=day,
                    completed_at=now,
                )
            )

        add(date(2026, 12, 6), 4, 3)
        add(date(2026, 11, 30), 6, 4)
        add(date(2026, 11, 29), 10, 10)  # minggu sebelumnya
        session.commit()

        summary = build_summary(
            session,
            "budi.santoso",
            timezone_name=TZ,
            now=now,
        )

    assert summary.week.questions_answered == 10
    assert summary.week.questions_correct == 7
    assert summary.week.accuracy == 70
    assert summary.week.attempts == 2
    assert summary.streak_days == 1
    assert summary.last_active_date == date(2026, 12, 6)


def test_accuracy_rounds_half_up() -> None:
    assert accuracy_percent(0, 0) == 0
    assert accuracy_percent(1, 8) == 13
    assert accuracy_percent(2, 3) == 67


def test_local_date_uses_wib_boundary() -> None:
    # 17:30 UTC = 00:30 WIB pada hari berikutnya.
    assert local_date_for(
        datetime(2026, 12, 5, 17, 30, tzinfo=timezone.utc),
        TZ,
    ) == date(2026, 12, 6)


def test_week_start_is_monday() -> None:
    assert week_start(date(2026, 12, 6)) == date(2026, 11, 30)


def test_calculate_streak() -> None:
    today = date(2026, 12, 6)
    yesterday = today - timedelta(days=1)

    assert calculate_streak([], today) == 0
    assert calculate_streak([today], today) == 1
    assert calculate_streak([today, yesterday], today) == 2
    assert calculate_streak([yesterday, yesterday - timedelta(days=1)], today) == 2
    assert calculate_streak([today - timedelta(days=2)], today) == 0
    assert calculate_streak([today, today - timedelta(days=2)], today) == 1
