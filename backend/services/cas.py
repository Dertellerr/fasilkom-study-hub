"""Klien CAS SSO UI yang mengikuti referensi `docs/sso-reference`.

Alur yang dipakai adalah redirect CAS standar:
1. Browser diarahkan ke halaman login SSO UI.
2. SSO UI mengembalikan `ticket` ke service URL kita.
3. Ticket divalidasi sekali ke `serviceValidate` memakai service URL yang sama.

Password tidak pernah melewati backend ini pada mode `cas`.
"""

from __future__ import annotations

import json
from urllib.parse import urlencode

import httpx
from defusedxml import ElementTree

from backend.config import Settings
from backend.models.user import UserProfile

from .org import lookup_org


class CASError(Exception):
    """Kesalahan umum saat berkomunikasi dengan CAS."""


class CASValidationError(CASError):
    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class CASUnavailableError(CASError):
    pass


def build_login_url(settings: Settings) -> str:
    params = {"service": settings.effective_cas_service_url}
    if settings.cas_renew:
        params["renew"] = "true"

    return f"{settings.cas_url}/login?{urlencode(params)}"


def build_logout_url(settings: Settings) -> str:
    query = urlencode(
        {
            "url": settings.public_app_url,
            "service": settings.public_app_url,
        }
    )
    return f"{settings.cas_url}/logout?{query}"


async def validate_ticket(settings: Settings, ticket: str) -> UserProfile:
    if not ticket:
        raise CASValidationError("Ticket CAS tidak ditemukan.", "TICKET_MISSING")

    validate_url = _validate_url(settings, ticket)
    headers = {
        "Accept": (
            "application/json, application/xml, text/xml, */*"
            if settings.cas_version == "3.0"
            else "application/xml, text/xml, */*"
        )
    }

    try:
        async with httpx.AsyncClient(
            timeout=settings.cas_timeout_seconds,
            follow_redirects=False,
        ) as client:
            response = await client.get(validate_url, headers=headers)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise CASUnavailableError(
            f"CAS mengembalikan status {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise CASUnavailableError("Tidak dapat menghubungi server CAS.") from exc

    body = response.text.strip()
    if not body:
        raise CASValidationError("Respons CAS kosong.", "EMPTY_RESPONSE")

    if body.startswith("{"):
        return _parse_json_response(body)
    if settings.cas_version == "1.0":
        return _parse_cas1_response(body)

    return _parse_xml_response(body)


def _validate_url(settings: Settings, ticket: str) -> str:
    path = "/serviceValidate"
    if settings.cas_version == "1.0":
        path = "/validate"
    elif settings.cas_version == "3.0":
        path = "/p3/serviceValidate"

    query = urlencode(
        {
            "service": settings.effective_cas_service_url,
            "ticket": ticket,
        }
    )
    return f"{settings.cas_url}{path}?{query}"


def _local_name(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower()


def _parse_xml_response(body: str) -> UserProfile:
    try:
        root = ElementTree.fromstring(body)
    except Exception as exc:  # noqa: BLE001 - defusedxml melempar beberapa tipe
        raise CASValidationError("Respons CAS bukan XML yang valid.") from exc

    failure = None
    success = None
    for element in root.iter():
        name = _local_name(element.tag)
        if name == "authenticationfailure":
            failure = element
        elif name == "authenticationsuccess":
            success = element

    if failure is not None:
        code = failure.attrib.get("code")
        message = (failure.text or "Autentikasi CAS gagal.").strip()
        raise CASValidationError(message, code)

    if success is None:
        raise CASValidationError("CAS tidak mengembalikan authenticationSuccess.")

    username = ""
    attributes: dict[str, str] = {}

    for child in success:
        name = _local_name(child.tag)
        if name == "user":
            username = (child.text or "").strip()
        elif name == "attributes":
            for attribute in child:
                key = _local_name(attribute.tag)
                if key:
                    attributes[key] = (attribute.text or "").strip()
        elif name not in {"proxies", "proxygrantingticket"} and child.text:
            attributes.setdefault(name, child.text.strip())

    if not username:
        raise CASValidationError("CAS tidak mengembalikan username.")

    return _build_user(username, attributes)


def _parse_json_response(body: str) -> UserProfile:
    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise CASValidationError("Respons JSON CAS tidak valid.") from exc

    service_response = data.get("serviceResponse") or data
    failure = service_response.get("authenticationFailure")
    if failure:
        code = failure.get("code") if isinstance(failure, dict) else None
        message = (
            failure.get("description")
            if isinstance(failure, dict)
            else "Autentikasi CAS gagal."
        )
        raise CASValidationError(str(message or "Autentikasi CAS gagal."), code)

    success = service_response.get("authenticationSuccess")
    if not isinstance(success, dict) or not success.get("user"):
        raise CASValidationError("CAS tidak mengembalikan authenticationSuccess.")

    raw_attributes = success.get("attributes") or {}
    attributes: dict[str, str] = {}
    if isinstance(raw_attributes, dict):
        for key, value in raw_attributes.items():
            if isinstance(value, list):
                value = value[0] if value else ""
            attributes[_local_name(key)] = str(value).strip()

    return _build_user(str(success["user"]).strip(), attributes)


def _parse_cas1_response(body: str) -> UserProfile:
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if len(lines) >= 2 and lines[0].lower() == "yes":
        return _build_user(lines[1], {})

    message = lines[0] if lines else "Autentikasi CAS gagal."
    raise CASValidationError(message, "CAS1_FAILED")


def _build_user(username: str, attributes: dict[str, str]) -> UserProfile:
    org_code = attributes.get("kd_org") or attributes.get("org_code")
    faculty, study_program = lookup_org(org_code)

    faculty = (
        attributes.get("fakultas")
        or attributes.get("faculty")
        or faculty
    )
    study_program = (
        attributes.get("prodi")
        or attributes.get("program_studi")
        or attributes.get("study_program")
        or study_program
    )

    role = (
        attributes.get("peran_user")
        or attributes.get("role")
        or "unknown"
    ).strip().lower()

    return UserProfile(
        username=username,
        name=(
            attributes.get("nama")
            or attributes.get("name")
            or attributes.get("ldap_cn")
            or username
        ),
        role=role,
        npm=attributes.get("npm") or None,
        nip=attributes.get("nip") or None,
        org_code=org_code or None,
        faculty=faculty or None,
        study_program=study_program or None,
    )
