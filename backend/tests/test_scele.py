"""Test sinkronisasi SCELE: parsing, login, dan upsert per akun."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.config import Settings, get_settings
from backend.db import get_engine
from backend.main import app
from backend.models.task import Task
from backend.routers import tasks as tasks_router
from backend.services import scele as scele_service
from backend.services.scele import (
    SceleAuthError,
    SceleUnavailableError,
    extract_sesskey,
    fetch_assignments,
    parse_events,
)

TZ = "Asia/Jakarta"


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "auth_mode": "mock",
        "environment": "development",
        "session_secret": "x" * 48,
        "public_app_url": "http://localhost:3000",
        "scele_mode": "mock",
    }
    values.update(overrides)
    return Settings(**values)


def _login(client: TestClient, username: str = "budi.santoso") -> None:
    response = client.post(
        "/api/auth/mock/login",
        json={"username": username, "password": "apa-saja"},
    )
    assert response.status_code == 200


def _timestamp(year: int, month: int, day: int, hour: int = 23) -> int:
    return int(
        datetime(year, month, day, hour, tzinfo=ZoneInfo(TZ)).timestamp()
    )


def _events() -> list[dict[str, object]]:
    return [
        {
            "id": 101,
            "name": "Tugas Individu 4 is due",
            "description": "<p>Integral tentu &amp; aplikasinya</p>",
            "modulename": "assign",
            "component": "mod_assign",
            "eventtype": "due",
            "timestart": _timestamp(2026, 12, 9),
            "courseid": 7,
            "instance": 55,
            "course": {
                "id": 7,
                "fullname": "CSGE601020 - Kalkulus 1",
                "shortname": "Kalkulus 1",
            },
        },
        {
            # Event "open" untuk assignment yang sama tidak boleh dobel.
            "id": 102,
            "name": "Tugas Individu 4",
            "description": "",
            "modulename": "assign",
            "component": "mod_assign",
            "eventtype": "open",
            "timestart": _timestamp(2026, 11, 25),
            "courseid": 7,
            "instance": 55,
            "course": {"id": 7, "fullname": "CSGE601020 - Kalkulus 1"},
        },
        {
            "id": 103,
            "name": "Kuis Logika",
            "description": "Bukan assignment.",
            "modulename": "quiz",
            "component": "mod_quiz",
            "eventtype": "due",
            "timestart": _timestamp(2026, 12, 10),
            "courseid": 9,
            "instance": 77,
            "course": {"id": 9, "fullname": "CSGE601030 - MATDIS 1"},
        },
    ]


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


def test_parse_events_normalizes_assignments() -> None:
    assignments = parse_events(_events(), TZ)

    assert len(assignments) == 1
    assignment = assignments[0]
    assert assignment.external_id == "scele:assign:7:55"
    assert assignment.matkul == "KALKULUS 1"
    assert assignment.title == "Tugas Individu 4"
    assert assignment.subtitle == "Integral tentu & aplikasinya"
    assert assignment.deadline == date(2026, 12, 9)


def test_fetch_assignments_direct_moodle_login() -> None:
    dashboard = (
        '<html><body><script>M.cfg = {"wwwroot":"https://scele.test",'
        '"sesskey":"sesskey-123","userid":42};</script></body></html>'
    )
    login_page = (
        '<html><body><form id="login" '
        'action="https://scele.test/login/index.php" method="post">'
        '<input type="hidden" name="logintoken" value="tok-1">'
        '<input type="text" name="username">'
        '<input type="password" name="password">'
        '<input type="submit" value="Log in">'
        "</form></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host != "scele.test":
            return httpx.Response(599)

        if request.url.path == "/login/index.php" and request.method == "GET":
            return httpx.Response(200, text=login_page)

        if request.url.path == "/login/index.php" and request.method == "POST":
            body = request.content.decode()
            assert "username=budi.santoso" in body
            assert "password=rahasia" in body
            assert "logintoken=tok-1" in body
            return httpx.Response(
                303,
                headers={
                    "Location": "https://scele.test/my/",
                    "Set-Cookie": "MoodleSession=abc; Path=/; HttpOnly",
                },
            )

        if request.url.path == "/my/":
            assert "MoodleSession=abc" in request.headers.get("cookie", "")
            return httpx.Response(200, text=dashboard)

        if request.url.path == "/lib/ajax/service.php":
            assert request.url.params.get("sesskey") == "sesskey-123"
            if request.url.params.get("info") == (
                "mod_assign_get_submission_status"
            ):
                payload = json.loads(request.content)
                assert payload[0]["args"] == {"assignid": 55}
                return httpx.Response(
                    200,
                    json=[
                        {
                            "error": False,
                            "data": {
                                "lastattempt": {
                                    "submission": {
                                        "status": "submitted",
                                        "timemodified": _timestamp(2026, 12, 9)
                                        - 86400,
                                    }
                                }
                            },
                        }
                    ],
                )
            payload = json.loads(request.content)
            assert payload[0]["methodname"] == (
                "core_calendar_get_action_events_by_timesort"
            )
            # Request dibuat sesederhana mungkin untuk kompatibilitas
            # dengan Moodle 3.11 yang dipakai SCELE.
            assert "limittononsuspendedevents" not in payload[0]["args"]
            # Moodle menolak limitnum di atas 50.
            assert 1 <= payload[0]["args"]["limitnum"] <= 50
            return httpx.Response(
                200,
                json=[{"error": False, "data": {"events": _events()}}],
            )

        return httpx.Response(404)

    import asyncio

    assignments = asyncio.run(
        fetch_assignments(
            _settings(
                scele_mode="live",
                scele_base_url="https://scele.test",
                scele_timeout_seconds=5,
            ),
            "budi.santoso",
            "rahasia",
            transport=httpx.MockTransport(handler),
        )
    )

    assert len(assignments) == 1
    assert assignments[0].deadline == date(2026, 12, 9)
    assert assignments[0].submission_status == "on_time"


def test_fetch_assignments_follows_cas_when_scele_redirects() -> None:
    dashboard = (
        '<html><body><script>M.cfg = {"sesskey":"sesskey-999"};</script>'
        "</body></html>"
    )
    cas_form = (
        '<html><body><form action="https://sso.test/cas2/login" method="post">'
        '<input type="hidden" name="execution" value="e1s1">'
        '<input type="text" name="username">'
        '<input type="password" name="password">'
        "</form></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "scele.test":
            if request.url.path == "/login/index.php":
                if "ticket" in request.url.params:
                    return httpx.Response(
                        303,
                        headers={
                            "Location": "https://scele.test/my/",
                            "Set-Cookie": "MoodleSession=cas; Path=/",
                        },
                    )
                return httpx.Response(
                    302,
                    headers={
                        "Location": (
                            "https://sso.test/cas2/login?"
                            "service=https%3A%2F%2Fscele.test%2Flogin"
                        )
                    },
                )
            if request.url.path == "/my/":
                return httpx.Response(200, text=dashboard)
            if request.url.path == "/lib/ajax/service.php":
                if request.url.params.get("info") == (
                    "mod_assign_get_submission_status"
                ):
                    return httpx.Response(
                        200,
                        json=[
                            {
                                "error": False,
                                "data": {
                                    "lastattempt": {
                                        "submission": {
                                            "status": "submitted",
                                            "timemodified": _timestamp(
                                                2026, 12, 9
                                            )
                                            + 3600,
                                        }
                                    }
                                },
                            }
                        ],
                    )
                return httpx.Response(
                    200,
                    json=[{"error": False, "data": {"events": _events()}}],
                )

        if request.url.host == "sso.test":
            if request.method == "GET":
                return httpx.Response(200, text=cas_form)
            body = request.content.decode()
            assert "username=budi.santoso" in body
            assert "password=rahasia" in body
            return httpx.Response(
                303,
                headers={
                    "Location": (
                        "https://scele.test/login/index.php"
                        "?authCAS=CAS&ticket=ST-1"
                    )
                },
            )

        return httpx.Response(599)

    import asyncio

    assignments = asyncio.run(
        fetch_assignments(
            _settings(
                scele_mode="live",
                scele_base_url="https://scele.test",
                cas_url="https://sso.test/cas2",
                scele_timeout_seconds=5,
            ),
            "budi.santoso",
            "rahasia",
            transport=httpx.MockTransport(handler),
        )
    )

    assert len(assignments) == 1
    assert assignments[0].submission_status == "late"


def test_sync_mock_is_idempotent_and_preserves_status(client: TestClient) -> None:
    _login(client)

    first = client.post("/api/tasks/sync-scele", json={})
    assert first.status_code == 200
    body = first.json()
    assert body["created"] == 3
    assert body["updated"] == 0
    assert body["mock"] is True
    assert all(task["source"] == "scele" for task in body["tasks"])
    assert all(task["externalId"] for task in body["tasks"])

    task = body["tasks"][0]
    patched = client.patch(
        f"/api/tasks/{task['id']}", json={"status": "PROSES"}
    )
    assert patched.status_code == 200

    second = client.post("/api/tasks/sync-scele", json={}).json()
    assert second["created"] == 0
    assert second["updated"] == 3
    assert len(second["tasks"]) == 3

    statuses = {item["id"]: item["status"] for item in second["tasks"]}
    assert statuses[task["id"]] == "PROSES"


def test_sync_stores_and_updates_submission_status(client: TestClient) -> None:
    from backend.db import get_session_factory
    from backend.services.scele import SceleAssignment
    from backend.services.tasks import sync_scele_tasks

    _login(client)
    deadline = date(2026, 12, 20)

    def assignment(status: str) -> SceleAssignment:
        return SceleAssignment(
            external_id="scele:assign:7:55",
            matkul="KALKULUS 1",
            title="Tugas Individu 4",
            subtitle=None,
            deadline=deadline,
            submission_status=status,
        )

    with get_session_factory()() as session:
        first = sync_scele_tasks(
            session,
            "budi.santoso",
            [assignment("on_time")],
            timezone_name=TZ,
            now=datetime(2026, 12, 6, tzinfo=timezone.utc),
        )
        assert first.created == 1
        assert first.tasks[0].submission_status == "on_time"

        # Status user (PROSES) tidak diubah sync, status submit SCELE berubah.
        from backend.services.tasks import update_task
        from backend.schemas.tasks import TaskUpdate

        update_task(
            session,
            "budi.santoso",
            first.tasks[0].id,
            TaskUpdate(status="PROSES"),
            timezone_name=TZ,
            now=datetime(2026, 12, 6, tzinfo=timezone.utc),
        )

        second = sync_scele_tasks(
            session,
            "budi.santoso",
            [assignment("late")],
            timezone_name=TZ,
            now=datetime(2026, 12, 6, tzinfo=timezone.utc),
        )
        assert second.created == 0
        assert second.updated == 1
        assert second.tasks[0].submission_status == "late"
        assert second.tasks[0].status == "PROSES"
        assert second.tasks[0].deadline == deadline


def test_sync_requires_password_in_live_mode(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        scele_mode="live"
    )
    _login(client)

    response = client.post("/api/tasks/sync-scele", json={})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "scele_password_required"


def test_sync_maps_invalid_credentials(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        scele_mode="live"
    )
    _login(client)

    async def reject(*args: object, **kwargs: object):
        raise SceleAuthError("ditolak")

    monkeypatch.setattr(tasks_router, "fetch_assignments", reject)

    response = client.post(
        "/api/tasks/sync-scele",
        json={"password": "salah"},
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "scele_invalid_credentials"


def test_sync_fallback_uses_mock_when_scele_unavailable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(
        scele_mode="fallback"
    )
    _login(client)

    async def offline(*args: object, **kwargs: object):
        raise SceleUnavailableError("mati")

    monkeypatch.setattr(tasks_router, "fetch_assignments", offline)

    response = client.post(
        "/api/tasks/sync-scele",
        json={"password": "apa-saja"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mock"] is True
    assert body["created"] == 3


def test_sync_is_scoped_per_sso_account(client: TestClient) -> None:
    _login(client, "budi.santoso")
    assert client.post("/api/tasks/sync-scele", json={}).json()["created"] == 3

    client.post("/api/auth/logout")
    _login(client, "siti.rahma")

    assert client.get("/api/tasks").json()["tasks"] == []
    assert client.post("/api/tasks/sync-scele", json={}).json()["created"] == 3
    assert len(client.get("/api/tasks").json()["tasks"]) == 3

    client.post("/api/auth/logout")
    _login(client, "budi.santoso")
    assert len(client.get("/api/tasks").json()["tasks"]) == 3


def test_sync_info_reports_mock_mode(client: TestClient) -> None:
    response = client.get("/api/tasks/sync-scele")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "mode": "mock",
        "requiresPassword": False,
        "mock": True,
    }


def test_sync_info_does_not_require_login(client: TestClient) -> None:
    assert client.get("/api/tasks/sync-scele").status_code == 200


def test_parse_events_ignores_unknown_payload() -> None:
    assert parse_events([], TZ) == []
    assert parse_events([{"modulename": "assign"}], TZ) == []


def test_extract_sesskey_supports_moodle_formats() -> None:
    assert extract_sesskey('{"sesskey":"abc123"}') == "abc123"
    assert extract_sesskey("{'sesskey':'def456'}") == "def456"
    assert (
        extract_sesskey('<input type="hidden" name="sesskey" value="ghi789">')
        == "ghi789"
    )
    assert (
        extract_sesskey('<input value="jkl012" name="sesskey" type="hidden">')
        == "jkl012"
    )
    assert extract_sesskey("/my/?sesskey=mno345&x=1") == "mno345"
    assert extract_sesskey("<html>tidak ada</html>") is None


def test_fetch_assignments_takes_sesskey_from_dashboard() -> None:
    # Halaman tempat login berakhir tidak memuat sesskey; sesskey wajib
    # diambil dari GET /my/ berikutnya memakai cookie MoodleSession.
    dashboard = (
        '<html><body><script>M.cfg = {"sesskey":"sesskey-dash"};'
        "</script></body></html>"
    )
    login_page = (
        '<html><body><form action="/login/index.php" method="post">'
        '<input type="text" name="username">'
        '<input type="password" name="password">'
        "</form></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/index.php" and request.method == "GET":
            return httpx.Response(200, text=login_page)
        if request.url.path == "/login/index.php" and request.method == "POST":
            return httpx.Response(
                200,
                text="<html>login selesai tanpa sesskey</html>",
                headers={"Set-Cookie": "MoodleSession=xyz; Path=/; HttpOnly"},
            )
        if request.url.path == "/my/":
            assert "MoodleSession=xyz" in request.headers.get("cookie", "")
            return httpx.Response(200, text=dashboard)
        if request.url.path == "/lib/ajax/service.php":
            assert request.url.params.get("sesskey") == "sesskey-dash"
            if request.url.params.get("info") == (
                "mod_assign_get_submission_status"
            ):
                return httpx.Response(
                    200,
                    json=[
                        {
                            "error": False,
                            "data": {
                                "lastattempt": {
                                    "submission": {
                                        "status": "unsubmitted",
                                        "timemodified": 0,
                                    }
                                }
                            },
                        }
                    ],
                )
            return httpx.Response(
                200,
                json=[{"error": False, "data": {"events": _events()}}],
            )
        return httpx.Response(404)

    import asyncio

    assignments = asyncio.run(
        fetch_assignments(
            _settings(
                scele_mode="live",
                scele_base_url="https://scele.test",
                scele_timeout_seconds=5,
            ),
            "budi.santoso",
            "rahasia",
            transport=httpx.MockTransport(handler),
        )
    )

    assert len(assignments) == 1
    assert assignments[0].external_id == "scele:assign:7:55"
    assert assignments[0].submission_status == "unsubmitted"


def test_scele_works_without_bs4(monkeypatch: pytest.MonkeyPatch) -> None:
    # Venv lama yang belum memasang beautifulsoup4 tidak boleh membuat
    # backend (termasuk login SSO) gagal start. Parser stdlib jadi fallback.
    monkeypatch.setattr(scele_service, "BeautifulSoup", None)

    form = scele_service._password_form_fields(
        '<form action="/login/index.php" method="post">'
        '<input type="hidden" name="logintoken" value="tok-1">'
        '<input type="text" name="username">'
        '<input type="password" name="password">'
        '<input type="submit" value="Log in">'
        "</form>"
    )
    assert form == (
        "/login/index.php",
        {"logintoken": "tok-1", "username": "", "password": ""},
    )

    assignments = parse_events(_events(), TZ)
    assert len(assignments) == 1
    assert assignments[0].subtitle == "Integral tentu & aplikasinya"
    assert assignments[0].matkul == "KALKULUS 1"


def test_classify_submission() -> None:
    due = 1_800_000_000
    assert scele_service._classify_submission("submitted", due - 60, due) == "on_time"
    assert scele_service._classify_submission("submitted", due, due) == "on_time"
    assert scele_service._classify_submission("submitted", due + 60, due) == "late"
    # Perpanjangan tenggat membuat pengumpulan sesudah due asli tetap on_time.
    assert (
        scele_service._classify_submission("submitted", due + 60, due, due + 3600)
        == "on_time"
    )
    assert scele_service._classify_submission("graded", due - 60, due) == "on_time"
    assert (
        scele_service._classify_submission("unsubmitted", None, due)
        == "unsubmitted"
    )
    assert scele_service._classify_submission("draft", due - 60, due) == "unsubmitted"
    assert scele_service._classify_submission(None, None, due) == "unsubmitted"
    assert scele_service._classify_submission("unknown", due - 60, due) is None


def test_extract_submission_info_shapes() -> None:
    modern = {
        "lastattempt": {
            "submission": {"status": "submitted", "timemodified": 123},
        },
        "status": {"extensionduedate": 999},
    }
    assert scele_service._extract_submission_info(modern) == (
        "submitted",
        123,
        999,
    )

    legacy = {"submissionstatus": "unsubmitted", "timemodified": 0}
    assert scele_service._extract_submission_info(legacy) == (
        "unsubmitted",
        None,
        None,
    )

    assert scele_service._extract_submission_info({}) == (None, None, None)
