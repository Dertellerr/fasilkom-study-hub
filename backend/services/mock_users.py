"""Pembuatan profil simulasi untuk mode `mock`.

Mode ini hanya untuk pengembangan lokal. Password tidak pernah disimpan,
dicatat, atau dipakai selain untuk memastikan field tidak kosong.
"""

import hashlib
import re

from backend.models.user import UserProfile

from .org import lookup_org

_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,119}$")
_NAME_SPLIT_RE = re.compile(r"[._-]+")
_DIGITS_RE = re.compile(r"\d+")

_MOCK_ORG_CODE = "01.00.12.01"


class InvalidUsernameError(ValueError):
    pass


def normalize_username(raw: str) -> str:
    value = raw.strip().lower()
    if "@" in value:
        value = value.split("@", 1)[0]
    if not _USERNAME_RE.fullmatch(value):
        raise InvalidUsernameError(
            "Username SSO hanya boleh berisi huruf, angka, titik, garis bawah, atau minus."
        )
    return value


def display_name(username: str) -> str:
    parts = [
        _DIGITS_RE.sub("", part)
        for part in _NAME_SPLIT_RE.split(username)
        if part
    ]
    words = [part.capitalize() for part in parts if part]
    return " ".join(words) or "Mahasiswa UI"


def mock_npm(username: str) -> str:
    digest = hashlib.sha256(username.encode("utf-8")).digest()
    number = int.from_bytes(digest[:4], "big") % 1_000_000
    return f"2406{number:06d}"


def build_mock_user(raw_username: str) -> UserProfile:
    username = normalize_username(raw_username)
    faculty, study_program = lookup_org(_MOCK_ORG_CODE)

    return UserProfile(
        username=username,
        name=display_name(username),
        role="mahasiswa",
        npm=mock_npm(username),
        org_code=_MOCK_ORG_CODE,
        faculty=faculty,
        study_program=study_program,
    )
