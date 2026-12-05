"""Pembuatan dan pembacaan sesi JWT yang disimpan di cookie HttpOnly."""

import time
import uuid
from dataclasses import dataclass

import jwt

from backend.config import Settings
from backend.models.user import UserProfile

ISSUER = "stucil-api"
AUDIENCE = "stucil-web"
SESSION_TYPE = "session"
CAS_STATE_TYPE = "cas_state"
CAS_STATE_TTL_SECONDS = 10 * 60


def create_session_token(user: UserProfile, settings: Settings) -> str:
    now = int(time.time())
    claims: dict[str, object] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": user.username,
        "iat": now,
        "nbf": now,
        "exp": now + settings.session_ttl_seconds,
        "typ": SESSION_TYPE,
        "name": user.name,
        "role": user.role,
    }

    optional_claims = {
        "npm": user.npm,
        "nip": user.nip,
        "org": user.org_code,
        "faculty": user.faculty,
        "prodi": user.study_program,
    }
    claims.update({key: value for key, value in optional_claims.items() if value})

    return jwt.encode(claims, settings.session_secret, algorithm="HS256")


def read_session_token(token: str | None, settings: Settings) -> UserProfile | None:
    if not token:
        return None

    try:
        claims = jwt.decode(
            token,
            settings.session_secret,
            algorithms=["HS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
        )
    except jwt.InvalidTokenError:
        return None

    if claims.get("typ") != SESSION_TYPE:
        return None

    username = claims.get("sub")
    name = claims.get("name")
    if not isinstance(username, str) or not isinstance(name, str):
        return None

    return UserProfile(
        username=username,
        name=name,
        role=str(claims.get("role") or "unknown"),
        npm=_optional_claim(claims, "npm"),
        nip=_optional_claim(claims, "nip"),
        org_code=_optional_claim(claims, "org"),
        faculty=_optional_claim(claims, "faculty"),
        study_program=_optional_claim(claims, "prodi"),
    )


@dataclass(frozen=True)
class CasState:
    return_to: str
    popup: bool = False


def create_cas_state_token(
    return_to: str,
    settings: Settings,
    *,
    popup: bool = False,
) -> str:
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "cas-state",
        "iat": now,
        "nbf": now,
        "exp": now + CAS_STATE_TTL_SECONDS,
        "typ": CAS_STATE_TYPE,
        "jti": uuid.uuid4().hex,
        "returnTo": return_to,
        "popup": popup,
    }
    return jwt.encode(claims, settings.session_secret, algorithm="HS256")


def read_cas_state_token(token: str | None, settings: Settings) -> CasState | None:
    if not token:
        return None

    try:
        claims = jwt.decode(
            token,
            settings.session_secret,
            algorithms=["HS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
        )
    except jwt.InvalidTokenError:
        return None

    if claims.get("typ") != CAS_STATE_TYPE:
        return None

    return_to = claims.get("returnTo")
    if not isinstance(return_to, str):
        return None

    return CasState(return_to=return_to, popup=bool(claims.get("popup")))


def _optional_claim(claims: dict[str, object], key: str) -> str | None:
    value = claims.get(key)
    return value if isinstance(value, str) and value else None
