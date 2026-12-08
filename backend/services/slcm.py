"""Klien SLCM UI untuk menarik jadwal kuliah mahasiswa.

SLCM (``https://slcm.ui.ac.id/akademik``) adalah aplikasi Nuxt yang memakai
Keycloak SSO UI (``https://login.ui.ac.id``) dan API internal di
``https://slcm.ui.ac.id/akademik/api``.

Alur yang dipakai backend:

1. Buka endpoint ``authorization`` Keycloak dengan authorization code + PKCE.
2. Isi form login Keycloak memakai username/password SSO UI yang dikirim
   pengguna sekali saat menekan tombol sync.
3. Tukar ``code`` menjadi access token Keycloak di endpoint token.
4. Panggil ``GET /user`` dengan Bearer token untuk memperoleh ``userToken``
   milik aplikasi SLCM (header ``X-App-Token``).
5. Panggil ``GET /course-plan/me/schedule`` dengan Bearer token + X-App-Token.

Tidak ada password, access token, atau userToken yang disimpan ke database,
JWT, atau log. Semuanya hanya hidup di memori satu request sinkronisasi.
"""

from __future__ import annotations

import base64
import hashlib
import html as html_lib
import json
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx

from backend.config import Settings

logger = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

_AUTH_PATH = "/protocol/openid-connect/auth"
_TOKEN_PATH = "/protocol/openid-connect/token"
_MAX_REDIRECTS = 8

_TIME_RE = re.compile(
    r"^(?P<hour>\d{1,2})[.:](?P<minute>\d{2})(?:[.:](?P<second>\d{2}))?$"
)
_COURSE_CODE_RE = re.compile(
    r"^\s*(?P<code>[A-Za-z]{2,8}\s*\d{3,}[A-Za-z0-9]*)\s*[-–—:]\s*",
)
_WHITESPACE_RE = re.compile(r"\s+")

_DAY_NAMES = {
    "senin": 1,
    "monday": 1,
    "mon": 1,
    "selasa": 2,
    "tuesday": 2,
    "tue": 2,
    "rabu": 3,
    "wednesday": 3,
    "wed": 3,
    "kamis": 4,
    "thursday": 4,
    "thu": 4,
    "jumat": 5,
    "jum'at": 5,
    "friday": 5,
    "fri": 5,
    "sabtu": 6,
    "saturday": 6,
    "sat": 6,
    "minggu": 7,
    "sunday": 7,
    "sun": 7,
}


class SlcmError(Exception):
    """Kesalahan umum saat berkomunikasi dengan SLCM."""


class SlcmAuthError(SlcmError):
    """Username/password SSO UI ditolak atau login tidak menghasilkan token."""


class SlcmSessionError(SlcmAuthError):
    """Login berhasil, tetapi sesi SLCM/Keycloak langsung tidak aktif."""


class SlcmUnavailableError(SlcmError):
    """SLCM/Keycloak tidak dapat dihubungi atau membalas error server."""


class SlcmParseError(SlcmError):
    """Balasan SLCM tidak sesuai struktur JSON yang dikenal."""


@dataclass(frozen=True)
class SlcmScheduleItem:
    """Satu kelas dari jadwal SLCM yang siap di-upsert ke database."""

    external_id: str
    course_name: str
    day_of_week: int
    start_time: str
    end_time: str
    course_code: str | None = None
    class_name: str | None = None
    room: str | None = None
    lecturer: str | None = None
    term: str | None = None


@dataclass(frozen=True)
class SlcmSchedule:
    items: list[SlcmScheduleItem]
    term: str | None = None


async def fetch_schedule(
    settings: Settings,
    username: str,
    password: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    now: datetime | None = None,
) -> SlcmSchedule:
    """Login ke SLCM lewat Keycloak lalu kembalikan jadwal kuliah.

    ``transport`` hanya dipakai test agar tidak menyentuh jaringan.
    """

    if not username.strip() or not password:
        raise SlcmAuthError("Username dan password SSO UI wajib diisi.")

    headers = {
        "User-Agent": _USER_AGENT,
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }

    try:
        async with httpx.AsyncClient(
            timeout=settings.slcm_timeout_seconds,
            follow_redirects=True,
            max_redirects=_MAX_REDIRECTS,
            headers=headers,
            transport=transport,
        ) as client:
            access_token = await _login_keycloak(
                client,
                settings,
                username.strip(),
                password,
            )
            app_token, user_info = await _fetch_app_token(
                client,
                settings,
                access_token,
            )
            payload = await _fetch_schedule_payload(
                client,
                settings,
                access_token,
                app_token,
            )
            parsed = parse_schedule(payload)
    except httpx.HTTPStatusError as exc:
        raise SlcmUnavailableError(
            f"SLCM mengembalikan status {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise SlcmUnavailableError(
            "Tidak dapat menghubungi server SLCM."
        ) from exc

    term = parsed.term or _term_from_user_info(user_info)
    if term and any(item.term is None for item in parsed.items):
        parsed = SlcmSchedule(
            items=[
                item if item.term else _replace_term(item, term)
                for item in parsed.items
            ],
            term=term,
        )

    return parsed


def _replace_term(item: SlcmScheduleItem, term: str) -> SlcmScheduleItem:
    return SlcmScheduleItem(
        external_id=item.external_id,
        course_name=item.course_name,
        day_of_week=item.day_of_week,
        start_time=item.start_time,
        end_time=item.end_time,
        course_code=item.course_code,
        class_name=item.class_name,
        room=item.room,
        lecturer=item.lecturer,
        term=term,
    )


# ---------------------------------------------------------------------------
# Keycloak / SLCM session
# ---------------------------------------------------------------------------


def _keycloak_base(settings: Settings) -> str:
    return f"{settings.slcm_keycloak_url}/realms/{settings.slcm_keycloak_realm}"


def _authorization_url(
    settings: Settings,
    *,
    state: str,
    code_challenge: str,
) -> str:
    params = {
        "client_id": settings.slcm_keycloak_client_id,
        "redirect_uri": settings.slcm_redirect_uri,
        "response_type": "code",
        "scope": "openid",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{_keycloak_base(settings)}{_AUTH_PATH}?{urlencode(params)}"


async def _login_keycloak(
    client: httpx.AsyncClient,
    settings: Settings,
    username: str,
    password: str,
) -> str:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")
    state = secrets.token_urlsafe(24)

    page = await client.get(
        _authorization_url(
            settings,
            state=state,
            code_challenge=challenge,
        )
    )
    _raise_for_auth_redirect(page, settings)

    if page.status_code in {401, 403}:
        raise SlcmAuthError(
            "SSO UI menolak permintaan login SLCM. Coba lagi nanti."
        )
    page.raise_for_status()

    form = _password_form_fields(page.text)
    if form is None:
        # Bila browser sudah punya sesi Keycloak (tidak mungkin untuk server
        # tanpa cookie), Keycloak bisa langsung mengembalikan code.
        code = _code_from_response(page, settings)
        if code:
            return await _exchange_code(
                client,
                settings,
                code=code,
                verifier=verifier,
            )
        raise SlcmAuthError(
            "Form login SSO UI tidak ditemukan. Struktur halaman login "
            "mungkin berubah."
        )

    form_action, data = form
    action = html_lib.unescape(form_action or "")
    if _host(action) != _host(settings.slcm_keycloak_url):
        raise SlcmUnavailableError(
            "Form login SSO UI mengarah ke host yang tidak dikenal."
        )

    data["username"] = username
    data["password"] = password
    data.setdefault("credentialId", "")

    try:
        response = await client.post(
            action,
            data=data,
            headers={
                "Referer": str(page.url),
                "Origin": _origin(settings.slcm_keycloak_url),
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
    finally:
        data["password"] = ""

    _raise_for_auth_redirect(response, settings)

    if response.status_code in {401, 403}:
        raise SlcmAuthError(
            "Username atau password SSO UI ditolak. Periksa kembali."
        )
    response.raise_for_status()

    code = _code_from_response(response, settings)
    if code:
        return await _exchange_code(
            client,
            settings,
            code=code,
            verifier=verifier,
        )

    # Keycloak mengembalikan form login lagi (biasanya dengan pesan error)
    # bila kredensial salah atau akun memerlukan aksi tambahan.
    if _password_form_fields(response.text) is not None:
        raise SlcmAuthError(
            "Username atau password SSO UI ditolak. Periksa kembali."
        )

    raise SlcmAuthError(
        "SSO UI tidak menyelesaikan login SLCM. Akun mungkin memerlukan "
        "verifikasi tambahan (mis. ganti password) lewat browser."
    )


def _raise_for_auth_redirect(response: httpx.Response, settings: Settings) -> None:
    params = response.url.params
    error = params.get("error")
    if not error:
        return

    description = params.get("error_description") or ""
    logger.warning(
        "Keycloak menolak login SLCM: %s (%s)",
        error,
        description[:200],
    )
    if error in {"access_denied", "invalid_user_credentials", "login_required"}:
        raise SlcmAuthError(
            "Username atau password SSO UI ditolak. Periksa kembali."
        )
    raise SlcmUnavailableError(
        "SSO UI menolak permintaan login SLCM. Coba lagi nanti."
    )


def _code_from_response(
    response: httpx.Response,
    settings: Settings,
) -> str | None:
    host = _host(str(response.url))
    allowed = {_host(settings.slcm_base_url), _host(settings.slcm_keycloak_url)}
    if host not in allowed:
        raise SlcmUnavailableError(
            "Login SLCM dialihkan ke host yang tidak dikenal."
        )
    return response.url.params.get("code")


async def _exchange_code(
    client: httpx.AsyncClient,
    settings: Settings,
    *,
    code: str,
    verifier: str,
) -> str:
    try:
        response = await client.post(
            f"{_keycloak_base(settings)}{_TOKEN_PATH}",
            data={
                "grant_type": "authorization_code",
                "client_id": settings.slcm_keycloak_client_id,
                "code": code,
                "redirect_uri": settings.slcm_redirect_uri,
                "code_verifier": verifier,
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
        )
    except httpx.HTTPError as exc:
        raise SlcmUnavailableError(
            "Tidak dapat menghubungi server login SSO UI."
        ) from exc

    if response.status_code in {400, 401, 403}:
        detail = _json_error(response)
        logger.warning(
            "Penukaran code Keycloak ditolak: status=%s error=%s",
            response.status_code,
            detail[:200],
        )
        raise SlcmAuthError(
            "Login SSO UI ke SLCM ditolak. Masukkan password sekali lagi."
        )

    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError as exc:
        raise SlcmParseError(
            "Balasan token SSO UI bukan JSON."
        ) from exc

    if not isinstance(payload, dict):
        raise SlcmParseError("Balasan token SSO UI tidak dikenali.")

    token = payload.get("access_token")
    if not isinstance(token, str) or not token.strip():
        raise SlcmParseError(
            "Balasan token SSO UI tidak berisi access token."
        )
    return token


def _json_error(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:200]
    if isinstance(payload, dict):
        parts = [
            str(payload.get(key))
            for key in ("error", "error_description")
            if payload.get(key)
        ]
        if parts:
            return " ".join(parts)
    return ""


async def _fetch_app_token(
    client: httpx.AsyncClient,
    settings: Settings,
    access_token: str,
) -> tuple[str, dict[str, Any]]:
    response = await client.get(
        f"{settings.slcm_api_base_url}/user",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
    )

    if response.status_code in {401, 403}:
        raise SlcmSessionError(
            "Sesi SSO UI untuk SLCM tidak aktif. Masukkan password sekali "
            "lagi untuk menyinkronkan."
        )
    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError as exc:
        raise SlcmParseError(
            "Balasan profil SLCM bukan JSON."
        ) from exc

    token = _find_token(payload)
    if not token:
        raise SlcmParseError(
            "Balasan profil SLCM tidak berisi userToken aplikasi."
        )

    user_info = _find_user_info(payload)
    return token, user_info


async def _fetch_schedule_payload(
    client: httpx.AsyncClient,
    settings: Settings,
    access_token: str,
    app_token: str,
) -> Any:
    response = await client.get(
        f"{settings.slcm_api_base_url}/course-plan/me/schedule",
        headers={
            "Authorization": f"Bearer {access_token}",
            "X-App-Token": app_token,
            "Accept": "application/json",
        },
    )

    if response.status_code in {401, 403}:
        raise SlcmSessionError(
            "Sesi SLCM kedaluwarsa. Masukkan password SSO UI sekali lagi "
            "untuk menyinkronkan."
        )
    response.raise_for_status()

    try:
        return response.json()
    except ValueError as exc:
        logger.warning(
            "Balasan jadwal SLCM bukan JSON (status=%s, content-type=%s).",
            response.status_code,
            response.headers.get("content-type"),
        )
        raise SlcmParseError(
            "Balasan jadwal SLCM bukan JSON. Struktur API mungkin berubah."
        ) from exc


def _find_token(payload: Any) -> str | None:
    """Cari userToken aplikasi di beberapa bentuk balasan /user."""

    keys = ("userToken", "user_token", "appToken", "app_token", "xAppToken")
    stack: list[Any] = [payload]
    seen = 0
    while stack and seen < 20:
        current = stack.pop()
        seen += 1
        if isinstance(current, dict):
            for key in keys:
                value = current.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
            stack.extend(
                value
                for value in current.values()
                if isinstance(value, (dict, list))
            )
        elif isinstance(current, list):
            stack.extend(
                value for value in current if isinstance(value, (dict, list))
            )
    return None


def _find_user_info(payload: Any) -> dict[str, Any]:
    stack: list[Any] = [payload]
    seen = 0
    while stack and seen < 20:
        current = stack.pop()
        seen += 1
        if isinstance(current, dict):
            user_info = current.get("userInfo") or current.get("user_info")
            if isinstance(user_info, dict):
                return user_info
            stack.extend(
                value
                for value in current.values()
                if isinstance(value, (dict, list))
            )
        elif isinstance(current, list):
            stack.extend(
                value for value in current if isinstance(value, (dict, list))
            )
    return {}


def _term_from_user_info(user_info: dict[str, Any]) -> str | None:
    for key in (
        "current_term",
        "currentTerm",
        "term",
        "academic_period",
        "academicPeriod",
    ):
        value = user_info.get(key)
        text = _text(value)
        if text:
            return text
    return None


# ---------------------------------------------------------------------------
# Parsing / normalisasi jadwal
# ---------------------------------------------------------------------------


def parse_schedule(payload: Any) -> SlcmSchedule:
    """Ubah balasan JSON SLCM menjadi daftar jadwal yang sudah dinormalisasi.

    Bentuk balasan yang didukung:

    - ``{"data": [...]}`` (bentuk saat ini)
    - ``{"data": {"schedule": [...], "term": "..."}}``
    - daftar JSON langsung

    Baris yang tidak lengkap dilewati. Bila balasan sama sekali tidak memuat
    daftar jadwal, ``SlcmParseError`` dilempar agar UI menampilkan pesan
    "struktur SLCM berubah" alih-alih diam-diam mengosongkan jadwal.
    """

    rows, term = _extract_rows(payload)
    if rows is None:
        raise SlcmParseError(
            "Struktur balasan jadwal SLCM tidak dikenali. API mungkin berubah."
        )

    items: dict[str, SlcmScheduleItem] = {}
    for row in rows:
        item = _parse_row(row, default_term=term)
        if item is None:
            continue
        # Balasan SLCM kadang memuat satu kelas lebih dari sekali (mis.
        # gabungan kuliah + responsi). Identitas external_id mencegah dobel.
        items[item.external_id] = item

    if rows and not items:
        raise SlcmParseError(
            "Struktur setiap baris jadwal SLCM tidak dikenali. API mungkin "
            "berubah."
        )

    term = term or next(
        (item.term for item in items.values() if item.term),
        None,
    )
    return SlcmSchedule(items=list(items.values()), term=term)


def _extract_rows(payload: Any) -> tuple[list[Any] | None, str | None]:
    if isinstance(payload, list):
        return payload, None

    if not isinstance(payload, dict):
        return None, None

    term = _first_text(
        payload,
        keys=(
            "term",
            "academic_period",
            "academicPeriod",
            "period",
            "semester",
            "tahun_ajaran",
            "tahunAjaran",
        ),
    )

    list_keys = (
        "data",
        "schedules",
        "schedule",
        "items",
        "classes",
        "course_plan",
        "coursePlan",
    )

    containers: list[dict[str, Any]] = [payload]
    data = payload.get("data")
    if isinstance(data, dict):
        containers.insert(0, data)
        term = term or _first_text(
            data,
            keys=(
                "term",
                "academic_period",
                "academicPeriod",
                "period",
                "semester",
                "tahun_ajaran",
                "tahunAjaran",
            ),
        )

    for container in containers:
        for key in list_keys:
            value = container.get(key)
            if isinstance(value, list):
                return value, term
            if isinstance(value, dict):
                nested_term = term or _first_text(
                    value,
                    keys=(
                        "term",
                        "academic_period",
                        "academicPeriod",
                        "period",
                        "semester",
                    ),
                )
                for nested_key in (
                    "schedules",
                    "schedule",
                    "items",
                    "classes",
                ):
                    nested = value.get(nested_key)
                    if isinstance(nested, list):
                        return nested, nested_term

    return None, term


def _parse_row(
    row: Any,
    *,
    default_term: str | None,
) -> SlcmScheduleItem | None:
    if not isinstance(row, dict):
        return None

    course = _first_dict(row, keys=("course", "mata_kuliah", "matkul"))
    class_info = _first_dict(
        row,
        keys=("class", "kelas", "class_info", "course_class"),
    )
    sources = [row, class_info, course]

    course_code = _first_text(
        *sources,
        keys=("course_code", "courseCode", "code", "kode_mk", "mk_code"),
    )
    course_name = _first_text(
        *sources,
        keys=(
            "course_name",
            "courseName",
            "name",
            "nama",
            "mk_name",
            "nama_mk",
            "matkul",
        ),
    )

    if not course_name and course_code:
        course_name = course_code
    if not course_name:
        return None

    if not course_code:
        match = _COURSE_CODE_RE.match(course_name)
        if match:
            course_code = _WHITESPACE_RE.sub("", match.group("code"))
            course_name = course_name[match.end() :]

    day = _day_of_week(
        _first_value(
            *sources,
            keys=(
                "day_code",
                "dayCode",
                "day_of_week",
                "dayOfWeek",
                "day",
                "hari",
            ),
        )
    )
    start = normalize_time(
        _first_value(
            *sources,
            keys=("start_time", "startTime", "jam_mulai", "jamMulai", "start"),
        )
    )
    end = normalize_time(
        _first_value(
            *sources,
            keys=("end_time", "endTime", "jam_selesai", "jamSelesai", "end"),
        )
    )

    if day is None or not start or not end:
        return None

    class_name = _first_text(
        *sources,
        keys=(
            "class_name",
            "className",
            "class",
            "section",
            "kelas",
            "class_code",
            "classCode",
        ),
    )
    room = _first_text(
        *sources,
        keys=("room", "location", "ruang", "lokasi"),
    )
    lecturer = _first_text(
        *sources,
        keys=(
            "lecturer",
            "lecturer_name",
            "lecturerName",
            "dosen",
            "pengajar",
            "teaching_team",
            "teachingTeam",
            "lecturers",
            "dosen_pengajar",
        ),
    )
    term = (
        _first_text(
            *sources,
            keys=(
                "term",
                "academic_period",
                "academicPeriod",
                "period",
                "semester",
                "tahun_ajaran",
                "tahunAjaran",
            ),
        )
        or default_term
    )

    external_id = _external_id(row, sources)
    course_name = _WHITESPACE_RE.sub(" ", course_name).strip()
    if not course_name:
        return None

    return SlcmScheduleItem(
        external_id=external_id,
        course_name=course_name[:200],
        day_of_week=day,
        start_time=start,
        end_time=end,
        course_code=(course_code or None) and course_code[:40],
        class_name=(class_name or None) and class_name[:60],
        room=(room or None) and room[:120],
        lecturer=(lecturer or None) and lecturer[:200],
        term=(term or None) and term[:40],
    )


def _external_id(row: dict[str, Any], sources: list[dict[str, Any]]) -> str:
    for source in sources:
        for key in (
            "id",
            "schedule_id",
            "scheduleId",
            "course_schedule_id",
            "class_schedule_id",
            "class_id",
        ):
            value = source.get(key)
            if isinstance(value, (str, int)) and str(value).strip():
                return f"slcm:{value}"

    identity = [
        _first_text(
            *sources,
            keys=("course_code", "courseCode", "code", "kode_mk"),
        )
        or _first_text(
            *sources,
            keys=(
                "course_name",
                "courseName",
                "name",
                "nama",
                "mk_name",
                "nama_mk",
                "matkul",
            ),
        ),
        _first_text(
            *sources,
            keys=(
                "class_name",
                "className",
                "class",
                "section",
                "kelas",
                "class_code",
                "classCode",
            ),
        ),
        str(
            _day_of_week(
                _first_value(
                    *sources,
                    keys=(
                        "day_code",
                        "dayCode",
                        "day_of_week",
                        "dayOfWeek",
                        "day",
                        "hari",
                    ),
                )
            )
            or ""
        ),
        normalize_time(
            _first_value(
                *sources,
                keys=(
                    "start_time",
                    "startTime",
                    "jam_mulai",
                    "jamMulai",
                    "start",
                ),
            )
        )
        or "",
        normalize_time(
            _first_value(
                *sources,
                keys=(
                    "end_time",
                    "endTime",
                    "jam_selesai",
                    "jamSelesai",
                    "end",
                ),
            )
        )
        or "",
        _first_text(
            *sources,
            keys=("room", "location", "ruang", "lokasi"),
        ),
    ]
    digest = hashlib.sha1("|".join(identity).encode("utf-8")).hexdigest()
    return f"slcm:{digest[:24]}"


def normalize_time(value: object) -> str | None:
    """Ubah ``"07.30"`` / ``"07:30:00"`` menjadi ``"07:30"``."""

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    match = _TIME_RE.match(text)
    if not match:
        return None

    hour = int(match.group("hour"))
    minute = int(match.group("minute"))
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def _day_of_week(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = int(value)
        if 1 <= number <= 7:
            return number
        if number == 0:
            # Beberapa API memakai 0 = Minggu (JS Date.getDay()).
            return 7
        return None
    if isinstance(value, str):
        text = value.strip().lower()
        if text.isdigit():
            return _day_of_week(int(text))
        return _DAY_NAMES.get(text)
    return None


# ---------------------------------------------------------------------------
# Utilitas kecil
# ---------------------------------------------------------------------------


def _first_value(*sources: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in keys:
            value = source.get(key)
            if value is not None:
                return value
    return None


def _first_text(*sources: dict[str, Any], keys: tuple[str, ...]) -> str:
    value = _first_value(*sources, keys=keys)
    return _text(value)


def _first_dict(*sources: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in keys:
            value = source.get(key)
            if isinstance(value, dict):
                return value
    return {}


def _text(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, str):
        return _WHITESPACE_RE.sub(" ", value).strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        parts = [_text(item) for item in value]
        return ", ".join(part for part in parts if part)
    if isinstance(value, dict):
        for key in ("name", "nama", "label", "title", "text", "value"):
            text = _text(value.get(key))
            if text:
                return text
    return ""


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


# ---------------------------------------------------------------------------
# Parser form login (tanpa bergantung pada BeautifulSoup)
# ---------------------------------------------------------------------------

_SKIPPED_INPUT_TYPES = {"submit", "button", "reset", "file", "checkbox", "radio"}


class _FormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict[str, Any]] = []
        self._current: dict[str, Any] | None = None

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        attributes = dict(attrs)
        if tag == "form":
            self._current = {
                "action": attributes.get("action"),
                "inputs": [],
            }
        elif tag == "input" and self._current is not None:
            self._current["inputs"].append(attributes)

    def handle_endtag(self, tag: str) -> None:
        if tag == "form" and self._current is not None:
            self.forms.append(self._current)
            self._current = None


def _password_form_fields(
    html: str,
) -> tuple[str | None, dict[str, str]] | None:
    """Action + field milik form pertama yang memuat input password."""

    parser = _FormParser()
    parser.feed(html)
    for form in parser.forms:
        inputs: list[dict[str, str | None]] = form["inputs"]
        if not any(
            (attrs.get("type") or "").lower() == "password" for attrs in inputs
        ):
            continue

        fields: dict[str, str] = {}
        for attrs in inputs:
            name = attrs.get("name")
            if not name:
                continue
            input_type = (attrs.get("type") or "text").lower()
            if input_type in _SKIPPED_INPUT_TYPES:
                continue
            fields[name] = attrs.get("value") or ""

        action = form.get("action")
        return (str(action) if action else None, fields)
    return None


def mock_schedule() -> SlcmSchedule:
    """Data contoh untuk pengembangan lokal saat SLCM tidak bisa dihubungi."""

    term = "2026/2027-1"
    samples = (
        ("kalkulus", "Kalkulus 1", "CSGE601020", "A", 1, "08:00", "09:40", "A.201", "Dr. Kalkulus"),
        ("ddp", "DDP 1", "CSGE601010", "B", 1, "13:00", "14:40", "Lab 1", "Tim DDP"),
        ("psd", "PSD", "CSGE601030", "A", 2, "10:00", "11:40", "B.101", "Dr. PSD"),
        ("matdis", "Matdis 1", "CSGE601040", "A", 3, "08:00", "09:40", "A.202", "Dr. Matdis"),
        ("fisika", "Fisika Dasar", "SCIE601020", "A", 3, "13:00", "14:40", "C.1", "Dr. Fisika"),
        ("aljabar", "Aljabar Linear", "CSGE601050", "A", 4, "10:00", "11:40", "B.102", "Dr. Aljabar"),
    )

    return SlcmSchedule(
        items=[
            SlcmScheduleItem(
                external_id=f"slcm:mock:{slug}",
                course_name=name,
                course_code=code,
                class_name=class_name,
                day_of_week=day,
                start_time=start,
                end_time=end,
                room=room,
                lecturer=lecturer,
                term=term,
            )
            for (
                slug,
                name,
                code,
                class_name,
                day,
                start,
                end,
                room,
                lecturer,
            ) in samples
        ],
        term=term,
    )
