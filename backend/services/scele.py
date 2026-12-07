"""Klien SCELE Fasilkom UI untuk menarik assignment ke papan Tugas.

Alur pengambilan data:

1. Buka ``/login/index.php?authCAS=CAS``. Bila SCELE mengalihkan ke CAS SSO UI,
   form CAS diisi dengan kredensial yang dikirim pengguna saat menekan tombol
   sync. Bila SCELE menampilkan form login Moodle langsung (kondisi SCELE saat
   ini), form itu yang dipakai.
2. Setelah cookie ``MoodleSession`` valid, ambil ``sesskey`` dari halaman
   ``/my/`` lalu panggil AJAX internal Moodle
   ``core_calendar_get_action_events_by_timesort``.
3. Normalisasi event ``mod_assign`` menjadi tugas: nama mata kuliah, judul,
   deskripsi singkat, dan deadline tanggal lokal.

Tidak ada password, cookie SCELE, atau tiket CAS yang disimpan di database,
JWT, atau log. Kredensial hanya hidup di memori satu request sinkronisasi.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, urljoin, urlparse
from zoneinfo import ZoneInfo

import httpx

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover - diuji lewat monkeypatch di test
    # BeautifulSoup hanya dipakai untuk scraping SCELE. Bila paketnya belum
    # terpasang di venv, backend (termasuk login SSO) tetap harus bisa start;
    # parser HTML stdlib di bawah menjadi fallback.
    BeautifulSoup = None  # type: ignore[assignment,misc]

from backend.config import Settings

logger = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

_LOGIN_PATH = "/login/index.php?authCAS=CAS"
_DASHBOARD_PATH = "/my/"
_AJAX_PATH = "/lib/ajax/service.php"
_CALENDAR_METHOD = "core_calendar_get_action_events_by_timesort"
_SUBMISSION_METHOD = "mod_assign_get_submission_status"
_MAX_REDIRECTS = 6

_SESSKEY_RES = (
    re.compile(r'"sesskey"\s*:\s*"([^"]+)"'),
    re.compile(r"'sesskey'\s*:\s*'([^']+)'"),
    re.compile(r'name=["\']sesskey["\'][^>]*?value=["\']([^"\']+)["\']'),
    re.compile(r'value=["\']([^"\']+)["\'][^>]*?name=["\']sesskey["\']'),
    re.compile(r"[?&]sesskey=([A-Za-z0-9_-]+)"),
)
_COURSE_CODE_RE = re.compile(
    r"^\s*[A-Z]{2,6}\s*\d{3,}[A-Z0-9]*\s*[-–—:]\s*",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")
_DUE_SUFFIX_RE = re.compile(r"\s+(?:is|are)\s+due\s*$", re.IGNORECASE)


class SceleError(Exception):
    """Kesalahan umum saat berkomunikasi dengan SCELE."""


class SceleAuthError(SceleError):
    """Username/password SCELE ditolak atau sesi tidak terbentuk."""


class SceleUnavailableError(SceleError):
    """SCELE tidak dapat dihubungi atau membalas dengan error server."""


class SceleParseError(SceleError):
    """Halaman/JSON SCELE tidak sesuai format yang dikenal."""


@dataclass(frozen=True)
class SceleAssignment:
    """Satu assignment SCELE yang siap di-upsert ke tabel ``tasks``."""

    external_id: str
    matkul: str
    title: str
    subtitle: str | None
    deadline: date
    # on_time / late / unsubmitted; diisi dari status submit SCELE.
    submission_status: str | None = None
    # Hanya untuk mengambil status submit; tidak disimpan ke database.
    assign_id: int | None = None
    due_timestamp: int | None = None


async def fetch_assignments(
    settings: Settings,
    username: str,
    password: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    now: datetime | None = None,
) -> list[SceleAssignment]:
    """Login ke SCELE lalu kembalikan assignment dalam jendela waktu sync.

    ``transport`` hanya dipakai test agar tidak menyentuh jaringan.
    """

    if not username.strip() or not password:
        raise SceleAuthError("Username dan password SCELE wajib diisi.")

    headers = {
        "User-Agent": _USER_AGENT,
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }

    try:
        async with httpx.AsyncClient(
            timeout=settings.scele_timeout_seconds,
            follow_redirects=True,
            max_redirects=_MAX_REDIRECTS,
            headers=headers,
            transport=transport,
        ) as client:
            html = await _login(client, settings, username.strip(), password)
            sesskey = extract_sesskey(html)
            if not sesskey:
                raise SceleAuthError(
                    "Sesi SCELE tidak terbentuk. Periksa username/password."
                )

            events = await _fetch_calendar_events(
                client,
                settings,
                sesskey,
                now=now,
            )
            assignments = parse_events(events, settings.gym_timezone)
            assignments = await _enrich_submission_statuses(
                client,
                settings,
                sesskey,
                assignments,
            )
    except httpx.HTTPStatusError as exc:
        raise SceleUnavailableError(
            f"SCELE mengembalikan status {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise SceleUnavailableError("Tidak dapat menghubungi server SCELE.") from exc

    return assignments


async def _login(
    client: httpx.AsyncClient,
    settings: Settings,
    username: str,
    password: str,
) -> str:
    base = settings.scele_base_url
    page = await client.get(f"{base}{_LOGIN_PATH}")

    if _is_cas(page, settings):
        await _login_via_cas(client, settings, page, username, password)
    elif _is_scele(page, settings):
        await _login_direct(client, settings, page, username, password)
    else:
        raise SceleUnavailableError(
            "SCELE mengalihkan ke halaman yang tidak dikenal."
        )

    # Sesskey selalu diambil dari dashboard /my/ (sesuai alur AJAX Moodle),
    # bukan dari halaman tempat login berakhir. Cookie MoodleSession yang
    # terpasang di client dipakai untuk request ini. Bila login gagal,
    # /my/ akan mengalihkan kembali ke halaman login.
    dashboard = await client.get(f"{base}{_DASHBOARD_PATH}")
    if not _is_scele(dashboard, settings):
        raise SceleAuthError(
            "Username atau password SCELE ditolak. Periksa kembali."
        )
    if "/login" in urlparse(str(dashboard.url)).path:
        raise SceleAuthError(
            "Username atau password SCELE ditolak. Periksa kembali."
        )
    if not extract_sesskey(dashboard.text):
        raise SceleAuthError(
            "Sesi SCELE tidak terbentuk. Periksa username/password."
        )
    return dashboard.text


async def _login_direct(
    client: httpx.AsyncClient,
    settings: Settings,
    page: httpx.Response,
    username: str,
    password: str,
) -> str:
    """Login memakai form Moodle langsung (tanpa redirect CAS)."""

    parsed_form = _password_form_fields(page.text)
    if parsed_form is None:
        raise SceleParseError(
            "Form login SCELE tidak ditemukan. Coba lagi nanti."
        )

    form_action, data = parsed_form
    action = urljoin(str(page.url), form_action or "/login/index.php")
    if not _allowed_host(action, settings, {_host(settings.scele_base_url)}):
        raise SceleUnavailableError("Form login SCELE mengarah ke host asing.")

    data["username"] = username
    data["password"] = password
    data.setdefault("anchor", "")

    try:
        response = await client.post(
            action,
            data=data,
            headers={
                "Referer": str(page.url),
                "Origin": _origin(settings.scele_base_url),
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
    finally:
        data["password"] = ""

    if not _is_scele(response, settings):
        raise SceleUnavailableError("SCELE mengalihkan ke host yang tidak dikenal.")
    return response.text


async def _login_via_cas(
    client: httpx.AsyncClient,
    settings: Settings,
    page: httpx.Response,
    username: str,
    password: str,
) -> str:
    """Isi form CAS SSO UI dan lanjutkan sampai kembali ke SCELE."""

    parsed_form = _password_form_fields(page.text)
    if parsed_form is None:
        raise SceleParseError("Form login SSO UI tidak ditemukan.")

    form_action, data = parsed_form
    action = urljoin(str(page.url), form_action or "")
    if not _allowed_host(action, settings, {_host(settings.cas_url)}):
        raise SceleUnavailableError("Form login SSO UI mengarah ke host asing.")

    data["username"] = username
    data["password"] = password
    data.setdefault("_eventId", "submit")

    try:
        response = await client.post(
            action,
            data=data,
            headers={
                "Referer": str(page.url),
                "Origin": _origin(settings.cas_url),
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
    finally:
        data["password"] = ""

    # CAS kadang menampilkan halaman perantara (mis. peringatan password)
    # dengan link ke SCELE yang sudah membawa tiket. Ikuti link itu.
    if _is_cas(response, settings):
        ticket_url = _ticket_link(response.text, settings)
        if not ticket_url:
            raise SceleAuthError(
                "SSO UI meminta verifikasi tambahan. Selesaikan lewat browser "
                "lalu coba sync lagi."
            )
        response = await client.get(ticket_url)

    if not _is_scele(response, settings):
        raise SceleUnavailableError("SCELE tidak kembali setelah login SSO UI.")
    return response.text


# Moodle membatasi `limitnum` kalender maksimal 50 ("Limit must be between
# 1 and 50"). Jendela sync yang panjang dibagi per 30 hari agar semua
# assignment tetap terambil dalam batas itu.
_CALENDAR_LIMIT = 50
_CALENDAR_WINDOW_SECONDS = 30 * 86400


async def _fetch_calendar_events(
    client: httpx.AsyncClient,
    settings: Settings,
    sesskey: str,
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    current = now or datetime.now(timezone.utc)
    timesortfrom = int(current.timestamp()) - settings.scele_sync_days_before * 86400
    timesortto = int(current.timestamp()) + settings.scele_sync_days_after * 86400

    events: list[dict[str, Any]] = []
    window_start = timesortfrom
    while window_start <= timesortto:
        window_end = min(
            window_start + _CALENDAR_WINDOW_SECONDS - 1,
            timesortto,
        )
        events.extend(
            await _fetch_calendar_window(
                client,
                settings,
                sesskey,
                timesortfrom=window_start,
                timesortto=window_end,
            )
        )
        window_start = window_end + 1

    return events


async def _fetch_calendar_window(
    client: httpx.AsyncClient,
    settings: Settings,
    sesskey: str,
    *,
    timesortfrom: int,
    timesortto: int,
) -> list[dict[str, Any]]:
    payload = [
        {
            "index": 0,
            "methodname": _CALENDAR_METHOD,
            "args": {
                "limitnum": _CALENDAR_LIMIT,
                "timesortfrom": timesortfrom,
                "timesortto": timesortto,
                # Catatan: parameter opsional `limittononsuspendedevents`
                # sengaja tidak dikirim agar request sesederhana mungkin dan
                # kompatibel dengan berbagai versi Moodle (SCELE saat ini
                # 3.11); default dari sisi server yang dipakai.
            },
        }
    ]
    url = (
        f"{settings.scele_base_url}{_AJAX_PATH}"
        f"?sesskey={quote(sesskey)}&info={_CALENDAR_METHOD}"
    )

    response = await client.post(
        url,
        json=payload,
        headers={
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"{settings.scele_base_url}{_DASHBOARD_PATH}",
        },
    )

    if response.status_code in {401, 403}:
        raise SceleAuthError(
            "Sesi SCELE kedaluwarsa saat mengambil kalender. Coba sync lagi."
        )
    response.raise_for_status()

    try:
        data = response.json()
    except ValueError as exc:
        logger.warning(
            "Balasan kalender SCELE bukan JSON (status=%s, content-type=%s).",
            response.status_code,
            response.headers.get("content-type"),
        )
        raise SceleParseError("Balasan kalender SCELE bukan JSON.") from exc

    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        logger.warning(
            "Balasan kalender SCELE bentuk tak dikenal (status=%s).",
            response.status_code,
        )
        raise SceleParseError("Balasan kalender SCELE tidak dikenali.")

    first = data[0]
    if first.get("error"):
        message = _moodle_error_message(first)
        logger.warning("SCELE menolak permintaan kalender: %s", message)
        raise SceleParseError(
            f"SCELE menolak permintaan kalender: {message}"
        )

    body = first.get("data")
    if not isinstance(body, dict):
        return []

    events = body.get("events")
    return events if isinstance(events, list) else []


async def _enrich_submission_statuses(
    client: httpx.AsyncClient,
    settings: Settings,
    sesskey: str,
    assignments: list[SceleAssignment],
) -> list[SceleAssignment]:
    """Isi status submit tiap assignment dari SCELE.

    Kegagalan mengambil status satu assignment tidak menggagalkan sync;
    status assignment itu dibiarkan kosong (null) dan dicatat di log.
    """

    enriched: list[SceleAssignment] = []
    for assignment in assignments:
        submission_status = assignment.submission_status
        if assignment.assign_id is not None and assignment.due_timestamp:
            try:
                submission_status = await _fetch_submission_status(
                    client,
                    settings,
                    sesskey,
                    assignment,
                )
            except SceleAuthError:
                raise
            except SceleError as exc:
                logger.warning(
                    "Status submit SCELE %s tidak diketahui: %s",
                    assignment.external_id,
                    exc,
                )
        enriched.append(
            replace(assignment, submission_status=submission_status)
        )
    return enriched


async def _fetch_submission_status(
    client: httpx.AsyncClient,
    settings: Settings,
    sesskey: str,
    assignment: SceleAssignment,
) -> str | None:
    payload = [
        {
            "index": 0,
            "methodname": _SUBMISSION_METHOD,
            "args": {"assignid": assignment.assign_id},
        }
    ]
    url = (
        f"{settings.scele_base_url}{_AJAX_PATH}"
        f"?sesskey={quote(sesskey)}&info={_SUBMISSION_METHOD}"
    )

    try:
        response = await client.post(
            url,
            json=payload,
            headers={
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": f"{settings.scele_base_url}{_DASHBOARD_PATH}",
            },
        )
    except httpx.HTTPError as exc:
        raise SceleUnavailableError(
            "Tidak dapat menghubungi server SCELE."
        ) from exc

    if response.status_code in {401, 403}:
        raise SceleAuthError(
            "Sesi SCELE kedaluwarsa saat mengambil status submit."
        )
    try:
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise SceleUnavailableError(
            "SCELE mengembalikan status "
            f"{response.status_code} saat mengambil status submit."
        ) from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise SceleParseError("Balasan status submit SCELE bukan JSON.") from exc

    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise SceleParseError("Balasan status submit SCELE tidak dikenali.")

    first = data[0]
    if first.get("error"):
        raise SceleParseError(
            "SCELE menolak permintaan status submit: "
            f"{_moodle_error_message(first)}"
        )

    body = first.get("data")
    if not isinstance(body, dict):
        raise SceleParseError("Balasan status submit SCELE tidak dikenali.")

    raw_status, timemodified, extension_due = _extract_submission_info(body)
    return _classify_submission(
        raw_status,
        timemodified,
        assignment.due_timestamp,
        extension_due,
    )


def _extract_submission_info(
    data: dict[str, Any],
) -> tuple[str | None, int | None, int | None]:
    """Ambil (status mentah, timemodified, extension duedate) dari balasan.

    Bentuk balasan berbeda antar versi Moodle: versi lama memakai
    ``submissionstatus``/``timemodified`` di level atas, versi yang lebih
    baru memakai ``lastattempt.submission.status``. Semua didukung di sini.
    """

    candidates: list[dict[str, Any]] = []
    last_attempt = data.get("lastattempt")
    if isinstance(last_attempt, dict):
        submission = last_attempt.get("submission")
        if isinstance(submission, dict):
            candidates.append(submission)
        candidates.append(last_attempt)
    candidates.append(data)
    status_object = data.get("status")
    if isinstance(status_object, dict):
        candidates.append(status_object)

    raw_status: str | None = None
    timemodified: int | None = None
    extension_due: int | None = None
    for candidate in candidates:
        if raw_status is None:
            value = candidate.get("submissionstatus") or candidate.get("status")
            if isinstance(value, str) and value.strip():
                raw_status = value.strip().lower()
        if timemodified is None:
            value = candidate.get("timemodified")
            if isinstance(value, (int, float)) and value > 0:
                timemodified = int(value)
        if extension_due is None:
            value = candidate.get("extensionduedate")
            if isinstance(value, (int, float)) and value > 0:
                extension_due = int(value)

    return raw_status, timemodified, extension_due


def _classify_submission(
    raw_status: str | None,
    timemodified: int | None,
    due_timestamp: int | None,
    extension_due: int | None = None,
) -> str | None:
    """Petakan status submit Moodle menjadi on_time / late / unsubmitted."""

    if raw_status is None or raw_status in {"unsubmitted", "draft", "new"}:
        return "unsubmitted"
    if raw_status in {"submitted", "graded"} or "submit" in raw_status:
        effective_due = due_timestamp
        if extension_due and effective_due:
            effective_due = max(effective_due, extension_due)
        if timemodified and effective_due and timemodified > effective_due:
            return "late"
        return "on_time"
    return None


def parse_events(
    events: list[Any],
    timezone_name: str,
) -> list[SceleAssignment]:
    """Ubah event kalender Moodle menjadi assignment unik."""

    tz = ZoneInfo(timezone_name)
    assignments: dict[str, SceleAssignment] = {}

    for event in events:
        if not isinstance(event, dict):
            continue

        module = str(event.get("modulename") or "").lower()
        component = str(event.get("component") or "").lower()
        if module != "assign" and component != "mod_assign":
            continue

        event_type = str(event.get("eventtype") or "").lower()
        if event_type and event_type not in {"due", "close"}:
            continue

        timestart = event.get("timestart")
        if not isinstance(timestart, (int, float)) or timestart <= 0:
            continue

        try:
            deadline = datetime.fromtimestamp(timestart, tz=tz).date()
        except (OSError, OverflowError, ValueError):
            continue

        course = event.get("course")
        course = course if isinstance(course, dict) else {}
        course_id = event.get("courseid") or course.get("id") or "0"
        instance = event.get("instance") or event.get("id") or timestart
        external_id = f"scele:assign:{course_id}:{instance}"

        matkul = normalize_matkul(
            course.get("fullname")
            or course.get("shortname")
            or event.get("coursename")
            or "SCELE"
        )
        title = _clean_text(event.get("name"), limit=200) or "Tugas SCELE"
        subtitle = _clean_text(event.get("description"), limit=300) or None

        try:
            assign_id = int(instance)
        except (TypeError, ValueError):
            assign_id = None

        candidate = SceleAssignment(
            external_id=external_id,
            matkul=matkul,
            title=title,
            subtitle=subtitle,
            deadline=deadline,
            assign_id=assign_id,
            due_timestamp=int(timestart),
        )

        # Satu assignment bisa muncul sebagai event "due" dan "close".
        # Simpan tenggat paling awal agar tidak dobel.
        existing = assignments.get(external_id)
        if existing is None or candidate.deadline < existing.deadline:
            assignments[external_id] = candidate

    return sorted(
        assignments.values(),
        key=lambda item: (item.deadline, item.matkul, item.title),
    )


def normalize_matkul(value: object) -> str:
    """Buang kode mata kuliah di depan nama dan rapikan spasinya."""

    text = _plain_text(value)
    text = _COURSE_CODE_RE.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text).strip(" -–—:")
    return (text or "SCELE").upper()[:120]


def extract_sesskey(html: str) -> str | None:
    for pattern in _SESSKEY_RES:
        match = pattern.search(html)
        if match:
            return match.group(1)
    return None


def mock_assignments(timezone_name: str) -> list[SceleAssignment]:
    """Data contoh untuk pengembangan lokal saat SCELE tidak bisa dihubungi."""

    today = datetime.now(ZoneInfo(timezone_name)).date()
    samples = (
        (
            "kalkulus-1",
            "KALKULUS 1",
            "Tugas Individu 4",
            "Integral tentu & aplikasinya",
            3,
        ),
        (
            "psd",
            "PSD",
            "TM 8: Sequential Logic",
            "Latihan rangkaian sekuensial",
            5,
        ),
        (
            "ddp-1",
            "DDP 1",
            "Tugas Pemrograman 3",
            "Rekursi & struktur data",
            9,
        ),
    )

    return [
        SceleAssignment(
            external_id=f"scele:mock:{slug}",
            matkul=matkul,
            title=title,
            subtitle=subtitle,
            deadline=today + timedelta(days=days),
        )
        for slug, matkul, title, subtitle, days in samples
    ]


_SKIPPED_INPUT_TYPES = {"submit", "button", "reset", "file", "checkbox", "radio"}


class _StdlibFormParser(HTMLParser):
    """Parser form minimal untuk lingkungan tanpa BeautifulSoup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict[str, Any]] = []
        self._current: dict[str, Any] | None = None

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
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


class _StdlibTextExtractor(HTMLParser):
    """Pengambil teks minimal untuk lingkungan tanpa BeautifulSoup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())


def _password_form_fields(
    html: str,
) -> tuple[str | None, dict[str, str]] | None:
    """Action + field milik form pertama yang memuat input password."""

    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for form in soup.find_all("form"):
            if not form.find("input", attrs={"type": "password"}):
                continue
            fields: dict[str, str] = {}
            for element in form.find_all("input"):
                name = element.get("name")
                if not name:
                    continue
                input_type = str(element.get("type") or "text").lower()
                if input_type in _SKIPPED_INPUT_TYPES:
                    continue
                fields[str(name)] = str(element.get("value") or "")
            action = form.get("action")
            return (str(action) if action else None, fields)
        return None

    parser = _StdlibFormParser()
    parser.feed(html)
    for form in parser.forms:
        inputs: list[dict[str, str | None]] = form["inputs"]
        if not any(
            (attrs.get("type") or "").lower() == "password" for attrs in inputs
        ):
            continue
        fields = {}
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


def _plain_text(value: object) -> str:
    if value is None:
        return ""
    if BeautifulSoup is not None:
        text = BeautifulSoup(str(value), "html.parser").get_text(" ", strip=True)
    else:
        extractor = _StdlibTextExtractor()
        extractor.feed(str(value))
        text = " ".join(extractor.parts)
    return _WHITESPACE_RE.sub(" ", unescape(text)).strip()


def _clean_text(value: object, *, limit: int) -> str:
    text = _DUE_SUFFIX_RE.sub("", _plain_text(value))
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _ticket_link(html: str, settings: Settings) -> str | None:
    base = unescape(settings.scele_base_url)
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.find_all("a", href=True):
            href = unescape(str(anchor["href"]))
            if href.startswith(base) and "ticket=" in href:
                return href

    # Fallback untuk halaman yang memakai redirect JavaScript.
    pattern = re.escape(base) + r"[^\"'<>\s]*?[?&]ticket=[^\"'<>\s]+"
    match = re.search(pattern, unescape(html))
    return match.group(0) if match else None


def _moodle_error_message(payload: dict[str, Any]) -> str:
    exception = payload.get("exception")
    if isinstance(exception, dict):
        message = exception.get("message")
        if isinstance(message, str) and message.strip():
            return _clean_text(message, limit=120)
    return "permintaan ditolak"


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _allowed_host(url: str, settings: Settings, allowed: set[str]) -> bool:
    return _host(url) in allowed


def _is_cas(response: httpx.Response, settings: Settings) -> bool:
    return _host(str(response.url)) == _host(settings.cas_url)


def _is_scele(response: httpx.Response, settings: Settings) -> bool:
    return _host(str(response.url)) == _host(settings.scele_base_url)
