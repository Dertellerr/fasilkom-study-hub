from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings, get_settings
from backend.main import app
from backend.models.user import UserProfile
from backend.services.cas import (
    CASInvalidCredentialsError,
    CASValidationError,
    _extract_login_error,
    _extract_ticket_from_html,
    _LoginFormParser,
    _parse_xml_response,
    build_login_url,
    login_with_password,
)
from backend.services.return_to import safe_return_to


def _mock_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "auth_mode": "mock",
        "environment": "development",
        "session_secret": "x" * 48,
        "public_app_url": "http://localhost:3000",
    }
    values.update(overrides)
    return Settings(**values)


def test_default_mode_is_cas() -> None:
    assert Settings().auth_mode == "cas"


def test_mock_login_me_logout() -> None:
    app.dependency_overrides[get_settings] = lambda: _mock_settings()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/mock/login",
                json={
                    "username": "budi.santoso",
                    "password": "apa-saja",
                    "returnTo": "/tugas",
                },
            )
            assert response.status_code == 200
            payload = response.json()
            assert payload["user"]["name"] == "Budi Santoso"
            assert payload["user"]["npm"].startswith("2406")
            assert payload["returnTo"] == "/tugas"

            me = client.get("/api/auth/me").json()
            assert me["authenticated"] is True
            assert me["user"]["username"] == "budi.santoso"

            logout = client.post("/api/auth/logout")
            assert logout.status_code == 200
            assert client.get("/api/auth/me").json()["authenticated"] is False
    finally:
        app.dependency_overrides.clear()


def test_mock_login_rejected_in_production() -> None:
    settings = _mock_settings(environment="production")
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/mock/login",
                json={
                    "username": "budi.santoso",
                    "password": "apa-saja",
                    "returnTo": "/tugas",
                },
            )

            assert response.status_code == 403
            assert client.get("/api/auth/me").json()["authenticated"] is False
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "value",
    ["https://evil.example", "//evil.example", "/\\evil", "/login", ""],
)
def test_safe_return_to_rejects_external(value: str) -> None:
    assert safe_return_to(value) == "/"


def test_safe_return_to_accepts_internal_path() -> None:
    assert safe_return_to("/tugas?tab=1") == "/tugas?tab=1"


def test_parse_cas_xml_attributes() -> None:
    user = _parse_xml_response(
        """<?xml version="1.0" encoding="UTF-8"?>
        <cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
          <cas:authenticationSuccess>
            <cas:user>budi.santoso</cas:user>
            <cas:attributes>
              <cas:nama>Budi Santoso</cas:nama>
              <cas:npm>2406123456</cas:npm>
              <cas:peran_user>mahasiswa</cas:peran_user>
              <cas:kd_org>01.00.12.01</cas:kd_org>
            </cas:attributes>
          </cas:authenticationSuccess>
        </cas:serviceResponse>"""
    )

    assert user.username == "budi.santoso"
    assert user.name == "Budi Santoso"
    assert user.faculty == "Fakultas Ilmu Komputer"
    assert user.study_program == "Ilmu Komputer"


def test_parse_cas_failure() -> None:
    with pytest.raises(CASValidationError) as error:
        _parse_xml_response(
            """<cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
            <cas:authenticationFailure code="INVALID_TICKET">
              Ticket tidak valid
            </cas:authenticationFailure>
            </cas:serviceResponse>"""
        )

    assert error.value.code == "INVALID_TICKET"


def test_cas_login_url_can_force_renew() -> None:
    settings = Settings(
        auth_mode="cas",
        environment="development",
        session_secret="x" * 48,
        public_app_url="https://stucil.example",
        cas_renew=True,
    )

    url = build_login_url(settings)

    assert url.startswith("https://sso.ui.ac.id/cas2/login?")
    assert "renew=true" in url
    assert (
        "service=https%3A%2F%2Fstucil.example%2Fapi%2Fauth%2Fcas%2Fcallback"
        in url
    )


def test_cas_flow_with_state_cookie() -> None:
    settings = Settings(
        auth_mode="cas",
        environment="development",
        session_secret="x" * 48,
        public_app_url="http://localhost:3000",
        cas_service_url="http://localhost:3000/api/auth/cas/callback",
    )
    user = UserProfile(
        username="budi.santoso",
        name="Budi Santoso",
        role="mahasiswa",
        npm="2406123456",
    )

    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            login = client.get(
                "/api/auth/cas/login?returnTo=/tugas",
                follow_redirects=False,
            )
            assert login.status_code == 307
            assert login.headers["location"].startswith(
                "https://sso.ui.ac.id/cas2/login?"
            )
            assert client.cookies.get("stucil_cas_state")

            with patch(
                "backend.services.cas.validate_ticket",
                new=AsyncMock(return_value=user),
            ):
                callback = client.get(
                    "/api/auth/cas/callback?ticket=ST-123",
                    follow_redirects=False,
                )

            assert callback.status_code == 303
            assert callback.headers["location"] == "/tugas"
            assert client.get("/api/auth/me").json()["authenticated"] is True
    finally:
        app.dependency_overrides.clear()


def _cas_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "auth_mode": "cas",
        "environment": "development",
        "session_secret": "x" * 48,
        "public_app_url": "http://localhost:3000",
        "cas_service_url": "http://localhost:3000/api/auth/cas/callback",
    }
    values.update(overrides)
    return Settings(**values)


def test_sso_login_sets_session_and_hides_password() -> None:
    settings = _cas_settings()
    user = UserProfile(
        username="budi.santoso",
        name="Budi Santoso",
        role="mahasiswa",
        npm="2406123456",
    )
    secret_password = "sangat-rahasia-123"

    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            with patch(
                "backend.services.cas.login_with_password",
                new=AsyncMock(return_value=user),
            ) as login:
                response = client.post(
                    "/api/auth/sso/login",
                    json={
                        "username": "budi.santoso",
                        "password": secret_password,
                        "returnTo": "/tugas",
                    },
                )

            assert response.status_code == 200
            assert login.await_count == 1
            assert login.await_args.args[1] == "budi.santoso"
            assert login.await_args.args[2] == secret_password
            assert response.json()["user"]["username"] == "budi.santoso"
            assert response.json()["returnTo"] == "/tugas"

            cookie_values = ";".join(
                f"{key}={value}" for key, value in client.cookies.items()
            )
            assert secret_password not in cookie_values
            assert secret_password not in response.text
            assert client.get("/api/auth/me").json()["authenticated"] is True
    finally:
        app.dependency_overrides.clear()


def test_sso_login_rejects_wrong_credentials() -> None:
    settings = _cas_settings()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            with patch(
                "backend.services.cas.login_with_password",
                new=AsyncMock(
                    side_effect=CASInvalidCredentialsError("Password salah")
                ),
            ):
                response = client.post(
                    "/api/auth/sso/login",
                    json={"username": "budi", "password": "salah"},
                )

            assert response.status_code == 401
            assert response.json()["detail"]["code"] == "sso_invalid_credentials"
            assert client.get("/api/auth/me").json()["authenticated"] is False
    finally:
        app.dependency_overrides.clear()


def test_sso_login_requests_browser_fallback() -> None:
    from backend.services.cas import CASBrowserRequiredError

    settings = _cas_settings()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            with patch(
                "backend.services.cas.login_with_password",
                new=AsyncMock(side_effect=CASBrowserRequiredError("captcha")),
            ):
                response = client.post(
                    "/api/auth/sso/login",
                    json={"username": "budi", "password": "apa-saja"},
                )

            assert response.status_code == 409
            assert response.json()["detail"]["code"] == "sso_browser_required"
    finally:
        app.dependency_overrides.clear()


def test_sso_login_disabled_in_mock_mode() -> None:
    app.dependency_overrides[get_settings] = lambda: _mock_settings()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/sso/login",
                json={"username": "budi", "password": "apa-saja"},
            )

            assert response.status_code == 403
            assert response.json()["detail"]["code"] == "sso_disabled"
    finally:
        app.dependency_overrides.clear()


def test_sso_login_validation_error_does_not_echo_password() -> None:
    settings = _cas_settings()
    too_long = "p" * 300

    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/sso/login",
                json={"username": "budi", "password": too_long},
            )

            assert response.status_code == 422
            assert too_long not in response.text
            assert response.json()["detail"][0]["loc"] == ["body", "password"]
    finally:
        app.dependency_overrides.clear()


def test_cas_popup_callback_returns_to_complete_page() -> None:
    settings = _cas_settings()
    user = UserProfile(username="budi.santoso", name="Budi Santoso")

    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            login = client.get(
                "/api/auth/cas/login?popup=1&returnTo=/tugas",
                follow_redirects=False,
            )
            assert login.status_code == 307

            with patch(
                "backend.services.cas.validate_ticket",
                new=AsyncMock(return_value=user),
            ):
                callback = client.get(
                    "/api/auth/cas/callback?ticket=ST-123",
                    follow_redirects=False,
                )

            location = callback.headers["location"]
            assert callback.status_code == 303
            assert location.startswith("/login/sso-complete?")
            assert "ok=1" in location
            assert "returnTo=%2Ftugas" in location
            assert client.get("/api/auth/me").json()["authenticated"] is True
    finally:
        app.dependency_overrides.clear()


def test_login_form_parser_reads_cas_fields() -> None:
    parser = _LoginFormParser()
    parser.feed(
        """
        <form id="fm1" action="/cas2/login;jsessionid=ABC?service=x" method="post">
          <input name="username" type="text" />
          <input name="password" type="password" />
          <input name="lt" type="hidden" value="LT-1-abc" />
          <input name="execution" type="hidden" value="e1s1" />
          <input name="_eventId" type="hidden" value="submit" />
          <input name="remember" type="checkbox" value="yes" />
        </form>
        """
    )

    assert parser.form_action == "/cas2/login;jsessionid=ABC?service=x"
    assert parser.inputs["lt"] == "LT-1-abc"
    assert parser.inputs["execution"] == "e1s1"
    assert parser.inputs["_eventId"] == "submit"
    assert "remember" not in parser.inputs


def test_login_error_is_extracted_from_cas_page() -> None:
    message = _extract_login_error(
        '<div id="status" class="alert alert-danger form-error">Password salah</div>'
    )

    assert message == "Password salah"


def test_ticket_is_extracted_from_cas_warning_page() -> None:
    settings = _cas_settings()
    warning_page = """
        <div class="errors">
          <h2>Your password expires in 138 days.</h2>
          <p>You will be redirected to your
             <a href="http://localhost:3000/api/auth/cas/callback?ticket=ST-368-abc-sso.ui.ac.id">application</a>
             automatically in 10 seconds.</p>
        </div>
        <script>
          setTimeout("redirectTo('http://localhost:3000/api/auth/cas/callback?ticket=ST-368-abc-sso.ui.ac.id')", 3000);
        </script>
    """

    assert (
        _extract_ticket_from_html(warning_page, settings)
        == "ST-368-abc-sso.ui.ac.id"
    )
    assert (
        _extract_ticket_from_html(
            '<a href="http://evil.example/callback?ticket=ST-evil">x</a>',
            settings,
        )
        is None
    )


def test_login_with_password_submits_form_and_returns_ticket() -> None:
    settings = _cas_settings()
    seen: dict[str, object] = {}
    user = UserProfile(username="budi.santoso", name="Budi Santoso")
    login_page = """
        <form id="fm1" action="/cas2/login;jsessionid=ABC?service=svc" method="post">
          <input name="username" type="text" />
          <input name="password" type="password" />
          <input name="lt" type="hidden" value="LT-1-abc" />
          <input name="execution" type="hidden" value="e1s1" />
          <input name="_eventId" type="hidden" value="submit" />
        </form>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and "/login" in request.url.path:
            return httpx.Response(200, text=login_page)
        if request.method == "POST":
            seen["form"] = dict(
                item.split("=", 1) for item in request.content.decode().split("&")
            )
            return httpx.Response(
                302,
                headers={
                    "location": (
                        "http://localhost:3000/api/auth/cas/callback"
                        "?ticket=ST-123"
                    )
                },
            )
        raise AssertionError(f"Permintaan tak terduga: {request.method} {request.url}")

    async def call() -> UserProfile:
        return await login_with_password(
            settings,
            "budi.santoso",
            "rahasia",
            transport=httpx.MockTransport(handler),
        )

    with patch(
        "backend.services.cas.validate_ticket",
        new=AsyncMock(return_value=user),
    ) as validate:
        result = asyncio.run(call())

    assert result.username == "budi.santoso"
    form = seen["form"]
    assert form["lt"] == "LT-1-abc"
    assert form["execution"] == "e1s1"
    assert form["username"] == "budi.santoso"
    assert form["password"] == "rahasia"
    assert validate.await_args.args[1] == "ST-123"


def test_login_with_password_reads_ticket_from_warning_page() -> None:
    settings = _cas_settings()
    user = UserProfile(username="budi.santoso", name="Budi Santoso")
    login_page = """
        <form id="fm1" action="/cas2/login;jsessionid=ABC?service=svc" method="post">
          <input name="username" type="text" />
          <input name="password" type="password" />
          <input name="lt" type="hidden" value="LT-1-abc" />
          <input name="execution" type="hidden" value="e1s1" />
        </form>
    """
    warning_page = """
        <html><body>
          <h2>Your password expires in 138 days.</h2>
          <p>You will be redirected to
            <a href="http://localhost:3000/api/auth/cas/callback?ticket=ST-368-abc">
              your application</a> automatically.
          </p>
          <script>
            setTimeout("redirectTo('http://localhost:3000/api/auth/cas/callback?ticket=ST-368-abc')", 3000);
          </script>
        </body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and "/login" in request.url.path:
            return httpx.Response(200, text=login_page)
        if request.method == "POST":
            return httpx.Response(200, text=warning_page)
        raise AssertionError(f"Permintaan tak terduga: {request.method} {request.url}")

    async def call() -> UserProfile:
        return await login_with_password(
            settings,
            "budi.santoso",
            "rahasia",
            transport=httpx.MockTransport(handler),
        )

    with patch(
        "backend.services.cas.validate_ticket",
        new=AsyncMock(return_value=user),
    ) as validate:
        result = asyncio.run(call())

    assert result.username == "budi.santoso"
    assert validate.await_args.args[1] == "ST-368-abc"
