"""Skema request/response REST API autentikasi."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        str_strip_whitespace=True,
    )


class UserOut(ApiModel):
    username: str
    name: str
    role: str = "mahasiswa"
    npm: str | None = None
    nip: str | None = None
    org_code: str | None = None
    faculty: str | None = None
    study_program: str | None = None


class MockLoginRequest(ApiModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    return_to: str | None = Field(default=None, max_length=2048)


class SsoLoginRequest(ApiModel):
    """Kredensial untuk login langsung ke CAS dari server STucil.

    `SecretStr` mencegah password ikut tercetak jika model di-repr atau
    di-log. Nilainya hanya dibaca sekali di endpoint lalu dibuang.
    """

    username: str = Field(min_length=1, max_length=120)
    password: SecretStr = Field(min_length=1, max_length=256)
    return_to: str | None = Field(default=None, max_length=2048)


class LoginResult(ApiModel):
    ok: bool = True
    user: UserOut
    return_to: str = "/"


class LogoutResult(ApiModel):
    ok: bool = True
    logout_url: str | None = None


class AuthState(ApiModel):
    authenticated: bool
    user: UserOut | None = None
    mode: Literal["mock", "cas"]


class AuthConfig(ApiModel):
    mode: Literal["mock", "cas"]
    mock_enabled: bool
    cas_enabled: bool
    cas_login_path: str = "/api/auth/cas/login"
