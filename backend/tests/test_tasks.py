from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.config import Settings, get_settings
from backend.db import get_engine
from backend.main import app
from backend.models.task import Task
from backend.services.tasks import days_left_for, local_today

TZ = "Asia/Jakarta"


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "auth_mode": "mock",
        "environment": "development",
        "session_secret": "x" * 48,
        "public_app_url": "http://localhost:3000",
    }
    values.update(overrides)
    return Settings(**values)


def _today() -> date:
    return datetime.now(ZoneInfo(TZ)).date()


def _task_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "matkul": "KALKULUS 1",
        "title": "Tugas Individu 4",
        "subtitle": "Integral tentu & aplikasinya",
        "deadline": (_today() + timedelta(days=3)).isoformat(),
    }
    payload.update(overrides)
    return payload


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
                connection.execute(delete(Task))
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_tasks_require_login(client: TestClient) -> None:
    assert client.get("/api/tasks").status_code == 401
    assert client.post("/api/tasks", json=_task_payload()).status_code == 401
    assert (
        client.patch("/api/tasks/1", json={"status": "PROSES"}).status_code
        == 401
    )
    assert client.delete("/api/tasks/1").status_code == 401


def test_create_task_defaults_to_belum_and_manual(client: TestClient) -> None:
    _login(client)

    response = client.post("/api/tasks", json=_task_payload())

    assert response.status_code == 201
    task = response.json()["task"]
    assert task["matkul"] == "KALKULUS 1"
    assert task["title"] == "Tugas Individu 4"
    assert task["subtitle"] == "Integral tentu & aplikasinya"
    assert task["status"] == "BELUM"
    assert task["source"] == "manual"
    assert task["externalId"] is None
    assert task["badgeInfo"] is None
    assert task["daysLeft"] == 3
    assert task["deadline"] == _task_payload()["deadline"]

    listed = client.get("/api/tasks")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["tasks"]] == [task["id"]]


def test_list_can_filter_by_matkul(client: TestClient) -> None:
    _login(client)
    kalkulus = client.post("/api/tasks", json=_task_payload()).json()["task"]
    psd = client.post(
        "/api/tasks",
        json=_task_payload(matkul="PSD", title="TM 7: Registers"),
    ).json()["task"]

    response = client.get("/api/tasks", params={"matkul": "psd"})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["tasks"]] == [psd["id"]]
    assert kalkulus["id"] != psd["id"]


def test_tasks_are_scoped_per_sso_account(client: TestClient) -> None:
    _login(client, "budi.santoso")
    task = client.post("/api/tasks", json=_task_payload()).json()["task"]

    client.post("/api/auth/logout")
    _login(client, "siti.rahma")

    assert client.get("/api/tasks").json()["tasks"] == []
    assert (
        client.patch(
            f"/api/tasks/{task['id']}",
            json={"status": "PROSES"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 404


def test_patch_updates_status_and_details(client: TestClient) -> None:
    _login(client)
    task = client.post("/api/tasks", json=_task_payload()).json()["task"]

    response = client.patch(
        f"/api/tasks/{task['id']}",
        json={"status": "PROSES", "title": "Tugas Individu 5"},
    )

    assert response.status_code == 200
    updated = response.json()["task"]
    assert updated["status"] == "PROSES"
    assert updated["title"] == "Tugas Individu 5"
    assert updated["subtitle"] == "Integral tentu & aplikasinya"

    cleared = client.patch(
        f"/api/tasks/{task['id']}",
        json={"subtitle": "", "badgeInfo": "NILAI 95"},
    ).json()["task"]
    assert cleared["subtitle"] is None
    assert cleared["badgeInfo"] == "NILAI 95"


def test_patch_rejects_invalid_status_and_empty_body(client: TestClient) -> None:
    _login(client)
    task = client.post("/api/tasks", json=_task_payload()).json()["task"]

    assert (
        client.patch(
            f"/api/tasks/{task['id']}",
            json={"status": "DONE"},
        ).status_code
        == 422
    )
    assert client.patch(f"/api/tasks/{task['id']}", json={}).status_code == 422


def test_create_validates_required_fields(client: TestClient) -> None:
    _login(client)

    assert (
        client.post("/api/tasks", json=_task_payload(title="   ")).status_code
        == 422
    )
    assert (
        client.post("/api/tasks", json=_task_payload(deadline="besok")).status_code
        == 422
    )


def test_delete_task_is_scoped_to_owner(client: TestClient) -> None:
    _login(client)
    task = client.post("/api/tasks", json=_task_payload()).json()["task"]

    response = client.delete(f"/api/tasks/{task['id']}")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "deletedId": task["id"]}
    assert client.get("/api/tasks").json()["tasks"] == []
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 404


def test_ensure_schema_columns_adds_submission_status(tmp_path) -> None:
    from sqlalchemy import create_engine, inspect, text

    from backend.db import ensure_schema_columns

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE tasks "
                "(id INTEGER PRIMARY KEY, user_id VARCHAR(120))"
            )
        )

    ensure_schema_columns(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("tasks")}
    assert "submission_status" in columns

    # Aman dipanggil berulang kali.
    ensure_schema_columns(engine)


def test_days_left_uses_local_date() -> None:
    now = datetime(2026, 12, 5, 17, 30, tzinfo=timezone.utc)  # 00:30 WIB
    today = local_today(TZ, now=now)

    assert today == date(2026, 12, 6)
    assert days_left_for(date(2026, 12, 9), today) == 3
    assert days_left_for(today, today) == 0
    assert days_left_for(date(2026, 12, 5), today) == -1
