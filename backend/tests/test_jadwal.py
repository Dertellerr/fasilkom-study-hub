"""Test Jadwal Kuliah: parsing SLCM, sinkronisasi, dan isolasi per akun."""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.config import Settings, get_settings
from backend.db import get_engine, get_session_factory
from backend.main import app
from backend.models.jadwal import ScheduleItem, ScheduleSyncState
from backend.routers import jadwal as jadwal_router
from backend.services.jadwal import sync_slcm_schedules
from backend.services.slcm import (
    SlcmAuthError,
    SlcmParseError,
    SlcmScheduleItem,
    SlcmSessionError,
    SlcmUnavailableError,
    fetch_schedule,
    parse_schedule,
)

TZ = "Asia/Jakarta"


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "auth_mode": "mock",
        "environment": "development",
        "session_secret": "x" * 48,
        "public_app_url": "http://localhost:3000",
        "slcm_mode": "mock",
    }
    values.update(overrides)
    return Settings(**values)


def _login(client: TestClient, username: str = "budi.santoso") -> None:
    client.post("/api/auth/logout")
    response = client.post(
        "/api/auth/mock/login",
        json={"username": username, "password": "apa-saja"},
    )
    assert response.status_code == 200


def _rows() -> list[dict[str, object]]:
    return [
        {
            "id": 11,
            "course_code": "CSGE601020",
            "course_name": "Kalkulus 1",
            "class_name": "A",
            "day_code": 1,
            "start_time": "08.00",
            "end_time": "09.40",
            "room": "A.201",
            "lecturer": "Dr. Kalkulus",
            "term": "2026/2027-1",
        },
        {
            "id": 12,
            "course_code": "CSGE601030",
            "course_name": "PSD",
            "class_name": "B",
            "day_code": 2,
            "start_time": "10.00",
            "end_time": "11.40",
            "room": "B.101",
            "lecturer": "Dr. PSD",
            "term": "2026/2027-1",
        },
    ]


def _manual_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "courseName": "Aljabar Linear",
        "courseCode": "CSGE601050",
        "className": "A",
        "dayOfWeek": 4,
        # 2026-09-10 adalah hari Kamis, sama dengan dayOfWeek di atas.
        "scheduledDate": "2026-09-10",
        "startTime": "10.00",
        "endTime": "11.40",
        "room": "B.102",
        "lecturer": "Dr. Aljabar",
        "term": "2026/2027-1",
    }
    payload.update(overrides)
    return payload


@pytest.fixture()
def client():
    app.dependency_overrides[get_settings] = lambda: _settings()
    try:
        with TestClient(app) as test_client:
            with get_engine().begin() as connection:
                connection.execute(delete(ScheduleItem))
                connection.execute(delete(ScheduleSyncState))
            yield test_client
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def test_parse_schedule_normalizes_current_slcm_shape() -> None:
    parsed = parse_schedule({"data": _rows()})

    assert parsed.term == "2026/2027-1"
    assert len(parsed.items) == 2

    kalkulus = parsed.items[0]
    assert kalkulus.external_id == "slcm:11"
    assert kalkulus.course_code == "CSGE601020"
    assert kalkulus.course_name == "Kalkulus 1"
    assert kalkulus.class_name == "A"
    assert kalkulus.day_of_week == 1
    assert kalkulus.start_time == "08:00"
    assert kalkulus.end_time == "09:40"
    assert kalkulus.room == "A.201"
    assert kalkulus.lecturer == "Dr. Kalkulus"
    assert kalkulus.term == "2026/2027-1"


def test_parse_schedule_accepts_nested_and_alias_fields() -> None:
    parsed = parse_schedule(
        {
            "data": {
                "schedule": [
                    {
                        "courseName": "CSGE601040 - Matdis 1",
                        "day": "Rabu",
                        "startTime": "08.00.00",
                        "endTime": "09.40.00",
                        "location": "A.202",
                        "dosen": "Dr. Matdis",
                        "kelas": "C",
                    }
                ],
                "term": "2026/2027-2",
            }
        }
    )

    assert parsed.term == "2026/2027-2"
    assert len(parsed.items) == 1
    item = parsed.items[0]
    assert item.course_code == "CSGE601040"
    assert item.course_name == "Matdis 1"
    assert item.day_of_week == 3
    assert item.start_time == "08:00"
    assert item.end_time == "09:40"
    assert item.room == "A.202"
    assert item.lecturer == "Dr. Matdis"
    assert item.class_name == "C"
    assert item.term == "2026/2027-2"


def test_parse_schedule_empty_list_is_valid() -> None:
    parsed = parse_schedule({"data": []})
    assert parsed.items == []
    assert parsed.term is None


def test_parse_schedule_rejects_unknown_structure() -> None:
    with pytest.raises(SlcmParseError):
        parse_schedule({"foo": "bar"})

    with pytest.raises(SlcmParseError):
        parse_schedule({"data": [{"course_name": "Tanpa hari dan jam"}]})


# ---------------------------------------------------------------------------
# Keycloak / SLCM client
# ---------------------------------------------------------------------------


_LOGIN_PAGE = """
<html><body>
<form method="post" action="https://login.test/realms/main/login-actions/authenticate?session_code=abc&amp;execution=def&amp;client_id=slcm-akademik&amp;tab_id=ghi">
  <input name="credentialId" type="hidden" value="">
  <input id="username" name="username" type="text" value="">
  <input id="password" name="password" type="password">
  <button name="login" type="submit">Sign In</button>
</form>
</body></html>
"""


def _settings_for_mock() -> Settings:
    return _settings(
        slcm_mode="live",
        slcm_base_url="https://slcm.test/akademik",
        slcm_api_base_url="https://slcm.test/akademik/api",
        slcm_keycloak_url="https://login.test",
        slcm_keycloak_realm="main",
        slcm_keycloak_client_id="slcm-akademik",
        slcm_redirect_uri="https://slcm.test/akademik/",
        slcm_timeout_seconds=5,
    )


def _transport(
    *,
    login_response: httpx.Response | None = None,
    user_status: int = 200,
    schedule_status: int = 200,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        path = request.url.path

        if host == "login.test":
            if path.endswith("/protocol/openid-connect/auth"):
                return httpx.Response(200, text=_LOGIN_PAGE)
            if path.endswith("/login-actions/authenticate"):
                body = request.content.decode()
                assert "username=budi.santoso" in body
                assert "password=rahasia" in body
                assert "credentialId=" in body
                if login_response is not None:
                    return login_response
                return httpx.Response(
                    303,
                    headers={
                        "Location": (
                            "https://slcm.test/akademik/"
                            "?state=probe&code=code-123"
                        )
                    },
                )
            if path.endswith("/protocol/openid-connect/token"):
                body = request.content.decode()
                assert "grant_type=authorization_code" in body
                assert "code=code-123" in body
                assert "code_verifier=" in body
                assert "client_id=slcm-akademik" in body
                return httpx.Response(
                    200,
                    json={
                        "access_token": "keycloak-token",
                        "token_type": "Bearer",
                    },
                )

        if host == "slcm.test":
            if path == "/akademik/":
                return httpx.Response(200, text="<html>spa</html>")
            if path == "/akademik/api/user":
                assert (
                    request.headers.get("authorization")
                    == "Bearer keycloak-token"
                )
                if user_status != 200:
                    return httpx.Response(user_status)
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "userInfo": {"current_term": "2026/2027-1"},
                            "userToken": "app-token",
                        }
                    },
                )
            if path == "/akademik/api/course-plan/me/schedule":
                assert (
                    request.headers.get("authorization")
                    == "Bearer keycloak-token"
                )
                assert request.headers.get("x-app-token") == "app-token"
                if schedule_status != 200:
                    return httpx.Response(schedule_status)
                return httpx.Response(200, json={"data": _rows()})

        return httpx.Response(599)

    return httpx.MockTransport(handler)


def test_fetch_schedule_completes_keycloak_and_slcm_api_flow() -> None:
    result = asyncio.run(
        fetch_schedule(
            _settings_for_mock(),
            "budi.santoso",
            "rahasia",
            transport=_transport(),
        )
    )

    assert result.term == "2026/2027-1"
    assert len(result.items) == 2
    assert result.items[0].external_id == "slcm:11"
    assert result.items[0].start_time == "08:00"


def test_fetch_schedule_rejects_wrong_password() -> None:
    wrong = _LOGIN_PAGE.replace(
        '<button name="login"',
        '<div>Invalid username or password.</div><button name="login"',
    )

    with pytest.raises(SlcmAuthError):
        asyncio.run(
            fetch_schedule(
                _settings_for_mock(),
                "budi.santoso",
                "rahasia",
                transport=_transport(login_response=httpx.Response(200, text=wrong)),
            )
        )


def test_fetch_schedule_maps_expired_slcm_session() -> None:
    with pytest.raises(SlcmSessionError):
        asyncio.run(
            fetch_schedule(
                _settings_for_mock(),
                "budi.santoso",
                "rahasia",
                transport=_transport(user_status=401),
            )
        )


# ---------------------------------------------------------------------------
# CRUD manual
# ---------------------------------------------------------------------------


def test_schedule_endpoints_require_login(client: TestClient) -> None:
    assert client.get("/api/jadwal").status_code == 401
    assert client.post("/api/jadwal", json=_manual_payload()).status_code == 401
    assert (
        client.patch("/api/jadwal/1", json={"room": "X"}).status_code == 401
    )
    assert client.delete("/api/jadwal/1").status_code == 401


def test_manual_schedule_crud(client: TestClient) -> None:
    _login(client)

    created = client.post("/api/jadwal", json=_manual_payload())
    assert created.status_code == 201
    schedule = created.json()["schedule"]
    assert schedule["courseName"] == "Aljabar Linear"
    assert schedule["source"] == "manual"
    assert schedule["scheduledDate"] == "2026-09-10"
    assert schedule["startTime"] == "10:00"
    assert schedule["endTime"] == "11:40"
    assert schedule["externalId"] is None

    listed = client.get("/api/jadwal")
    assert listed.status_code == 200
    body = listed.json()
    assert [item["id"] for item in body["schedules"]] == [schedule["id"]]
    assert body["lastSyncedAt"] is None

    updated = client.patch(
        f"/api/jadwal/{schedule['id']}",
        json={"courseName": "Aljabar Linear Lanjut", "room": ""},
    )
    assert updated.status_code == 200
    changed = updated.json()["schedule"]
    assert changed["courseName"] == "Aljabar Linear Lanjut"
    assert changed["room"] is None
    assert changed["endTime"] == "11:40"

    deleted = client.delete(f"/api/jadwal/{schedule['id']}")
    assert deleted.status_code == 200
    assert deleted.json() == {"ok": True, "deletedId": schedule["id"]}
    assert client.get("/api/jadwal").json()["schedules"] == []


def test_manual_schedule_validates_time_range(client: TestClient) -> None:
    _login(client)
    schedule = client.post("/api/jadwal", json=_manual_payload()).json()[
        "schedule"
    ]

    invalid_create = client.post(
        "/api/jadwal",
        json=_manual_payload(startTime="12.00", endTime="10.00"),
    )
    assert invalid_create.status_code == 422

    invalid_patch = client.patch(
        f"/api/jadwal/{schedule['id']}",
        json={"startTime": "12.00"},
    )
    assert invalid_patch.status_code == 422
    assert invalid_patch.json()["detail"]["code"] == "schedule_invalid_time"


def test_manual_schedule_scheduled_date_fallback_and_validation(
    client: TestClient,
) -> None:
    _login(client)

    # Klien lama tidak mengirim scheduledDate; server memakai Kamis pada
    # minggu berjalan (bukan menolak request).
    without_date = {
        key: value
        for key, value in _manual_payload().items()
        if key != "scheduledDate"
    }
    created = client.post("/api/jadwal", json=without_date)
    assert created.status_code == 201
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    monday = today - timedelta(days=today.isoweekday() - 1)
    expected: date = monday + timedelta(days=3)  # Kamis (dayOfWeek 4)
    assert created.json()["schedule"]["scheduledDate"] == expected.isoformat()

    # 2026-09-07 adalah Senin, sedangkan dayOfWeek pada payload adalah Kamis.
    mismatched = _manual_payload(scheduledDate="2026-09-07")
    assert client.post("/api/jadwal", json=mismatched).status_code == 422


def test_manual_schedule_day_change_shifts_date_within_same_week(
    client: TestClient,
) -> None:
    _login(client)
    schedule = client.post("/api/jadwal", json=_manual_payload()).json()[
        "schedule"
    ]
    assert schedule["scheduledDate"] == "2026-09-10"

    # Kamis -> Jumat pada minggu yang sama (bukan minggu berikutnya).
    updated = client.patch(
        f"/api/jadwal/{schedule['id']}", json={"dayOfWeek": 5}
    )
    assert updated.status_code == 200
    assert updated.json()["schedule"]["scheduledDate"] == "2026-09-11"


def test_legacy_manual_without_scheduled_date_stays_recurring(
    client: TestClient,
) -> None:
    _login(client)

    # Baris manual lama dibuat sebelum scheduled_date ada.
    with get_session_factory()() as session:
        session.add(
            ScheduleItem(
                username="budi.santoso",
                course_name="Jadwal Lama",
                day_of_week=2,
                scheduled_date=None,
                start_time="08:00",
                end_time="09:40",
                source="manual",
            )
        )
        session.commit()

    listed = client.get("/api/jadwal").json()["schedules"]
    assert len(listed) == 1
    assert listed[0]["scheduledDate"] is None


def test_schedule_is_scoped_per_sso_account(client: TestClient) -> None:
    _login(client, "budi.santoso")
    schedule = client.post("/api/jadwal", json=_manual_payload()).json()[
        "schedule"
    ]

    _login(client, "siti.rahma")
    assert client.get("/api/jadwal").json()["schedules"] == []
    assert (
        client.patch(
            f"/api/jadwal/{schedule['id']}",
            json={"room": "X"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/jadwal/{schedule['id']}").status_code == 404

    _login(client, "budi.santoso")
    assert len(client.get("/api/jadwal").json()["schedules"]) == 1


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------


def test_sync_mock_is_idempotent(client: TestClient) -> None:
    _login(client)

    first = client.post("/api/jadwal/sync-slcm", json={})
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["created"] == 6
    assert first_body["updated"] == 0
    assert first_body["mock"] is True
    assert first_body["term"] == "2026/2027-1"
    assert first_body["lastSyncedAt"]
    assert all(
        item["source"] == "slcm"
        and item["externalId"]
        and item["scheduledDate"] is None
        for item in first_body["schedules"]
    )

    second = client.post("/api/jadwal/sync-slcm", json={}).json()
    assert second["created"] == 0
    assert second["updated"] == 6
    assert second["deleted"] == 0
    assert len(second["schedules"]) == 6

    listed = client.get("/api/jadwal").json()
    assert len(listed["schedules"]) == 6
    assert listed["term"] == "2026/2027-1"
    assert listed["lastSyncedAt"]


def test_sync_info_reports_mode_without_login(client: TestClient) -> None:
    response = client.get("/api/jadwal/sync-slcm")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "mode": "mock",
        "requiresPassword": False,
        "mock": True,
    }


def test_sync_requires_password_in_live_mode(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        slcm_mode="live"
    )
    _login(client)

    response = client.post("/api/jadwal/sync-slcm", json={})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "slcm_password_required"


def test_sync_maps_invalid_credentials(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        slcm_mode="live"
    )
    _login(client)

    async def reject(*args: object, **kwargs: object):
        raise SlcmAuthError("ditolak")

    monkeypatch.setattr(jadwal_router, "fetch_schedule", reject)

    response = client.post(
        "/api/jadwal/sync-slcm",
        json={"password": "salah"},
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "slcm_invalid_credentials"


def test_sync_maps_expired_session(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        slcm_mode="live"
    )
    _login(client)

    async def expired(*args: object, **kwargs: object):
        raise SlcmSessionError("kedaluwarsa")

    monkeypatch.setattr(jadwal_router, "fetch_schedule", expired)

    response = client.post(
        "/api/jadwal/sync-slcm",
        json={"password": "apa-saja"},
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "slcm_session_expired"


def test_sync_maps_parse_error(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        slcm_mode="live"
    )
    _login(client)

    async def unreadable(*args: object, **kwargs: object):
        raise SlcmParseError("berubah")

    monkeypatch.setattr(jadwal_router, "fetch_schedule", unreadable)

    response = client.post(
        "/api/jadwal/sync-slcm",
        json={"password": "apa-saja"},
    )

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "slcm_parse_error"


def test_sync_fallback_uses_mock_when_slcm_unavailable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        slcm_mode="fallback"
    )
    _login(client)

    async def offline(*args: object, **kwargs: object):
        raise SlcmUnavailableError("mati")

    monkeypatch.setattr(jadwal_router, "fetch_schedule", offline)

    response = client.post(
        "/api/jadwal/sync-slcm",
        json={"password": "apa-saja"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mock"] is True
    assert body["created"] == 6


def test_sync_reconciles_slcm_rows_and_keeps_manual_rows(
    client: TestClient,
) -> None:
    with get_session_factory()() as session:
        first = sync_slcm_schedules(
            session,
            "budi.santoso",
            [
                SlcmScheduleItem(
                    external_id="slcm:1",
                    course_name="Kalkulus 1",
                    day_of_week=1,
                    start_time="08:00",
                    end_time="09:40",
                    term="2026/2027-1",
                ),
                SlcmScheduleItem(
                    external_id="slcm:2",
                    course_name="PSD",
                    day_of_week=2,
                    start_time="10:00",
                    end_time="11:40",
                    term="2026/2027-1",
                ),
            ],
            term="2026/2027-1",
            now=datetime(2026, 12, 7, tzinfo=timezone.utc),
        )
        assert (first.created, first.updated, first.deleted) == (2, 0, 0)

        manual = ScheduleItem(
            username="budi.santoso",
            course_name="Manual",
            day_of_week=5,
            start_time="07:00",
            end_time="08:00",
            source="manual",
        )
        session.add(manual)
        session.commit()

        second = sync_slcm_schedules(
            session,
            "budi.santoso",
            [
                SlcmScheduleItem(
                    external_id="slcm:1",
                    course_name="Kalkulus 1",
                    day_of_week=1,
                    start_time="08:00",
                    end_time="09:40",
                    term="2026/2027-1",
                )
            ],
            term="2026/2027-1",
            now=datetime(2026, 12, 8, tzinfo=timezone.utc),
        )

        assert (second.created, second.updated, second.deleted) == (0, 1, 1)
        names = {item.course_name for item in second.schedules}
        assert names == {"Kalkulus 1", "Manual"}


def test_sync_is_scoped_per_sso_account(client: TestClient) -> None:
    _login(client, "budi.santoso")
    assert client.post("/api/jadwal/sync-slcm", json={}).json()["created"] == 6

    _login(client, "siti.rahma")
    assert client.get("/api/jadwal").json()["schedules"] == []
    assert client.post("/api/jadwal/sync-slcm", json={}).json()["created"] == 6

    _login(client, "budi.santoso")
    assert len(client.get("/api/jadwal").json()["schedules"]) == 6
