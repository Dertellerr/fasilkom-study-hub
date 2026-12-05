from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings, get_settings
from backend.main import app
from backend.models.user import UserProfile
from backend.services.cas import (
    CASValidationError,
    _parse_xml_response,
    build_login_url,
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
