"""Klien CAS SSO UI yang mengikuti referensi `docs/sso-reference`.

Ada dua alur login:

1. **Langsung dari form STucil** (`login_with_password`): backend mengambil
   form login CAS, mengirim kredensial sekali, menangkap `ticket` dari redirect,
   lalu memvalidasinya. Password hanya hidup di memori selama satu request.
2. **Redirect/popup browser** (`build_login_url`): dipakai sebagai fallback bila
   CAS meminta captcha/verifikasi browser.

Pada kedua alur, ticket divalidasi sekali ke `serviceValidate` memakai service
URL yang sama dengan saat login.
"""

from __future__ import annotations

import json
import re
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlparse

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


class CASInvalidCredentialsError(CASError):
    """Username/password ditolak oleh CAS."""


class CASBrowserRequiredError(CASError):
    """CAS meminta captcha/verifikasi yang hanya bisa dilakukan browser."""


class CASAuthenticationError(CASError):
    """Alur login selesai tetapi CAS tidak memberikan ticket yang valid."""


_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
_CAPTCHA_MARKERS = ("captcha", "recaptcha", "hcaptcha", "g-recaptcha")
_LOGIN_ERROR_CLASS_RE = re.compile(
    r'<[^>]+class="[^"]*(?:form-error|alert-danger)[^"]*"[^>]*>(.*?)</[^>]+>',
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")
_MAX_LOGIN_REDIRECTS = 4


class _LoginFormParser(HTMLParser):
    """Ambil action form dan seluruh input tersembunyi dari halaman CAS."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.form_action: str | None = None
        self.inputs: dict[str, str] = {}
        self._inside_form = False
        self._done = False

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        if self._done:
            return

        attributes = dict(attrs)

        if tag == "form" and not self._inside_form:
            self._inside_form = True
            self.form_action = attributes.get("action")
            return

        if tag != "input" or not self._inside_form:
            return

        name = attributes.get("name")
        if not name:
            return

        input_type = (attributes.get("type") or "text").lower()
        if input_type in {"submit", "button", "reset", "file", "checkbox", "radio"}:
            return

        self.inputs[name] = attributes.get("value") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "form" and self._inside_form:
            self._inside_form = False
            self._done = True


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


async def login_with_password(
    settings: Settings,
    username: str,
    password: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> UserProfile:
    """Login ke CAS memakai kredensial yang dikirim form STucil.

    Password hanya dipakai untuk satu POST ke CAS dan tidak pernah ditulis ke
    log, database, cookie, atau respons. Parameter `transport` hanya dipakai
    oleh test.

    Bila CAS membalas dengan halaman perantara (mis. peringatan password akan
    kedaluwarsa), ticket diambil dari link/redirect di halaman itu.
    """

    if not username or not password:
        raise CASInvalidCredentialsError("Username dan password wajib diisi.")

    login_url = build_login_url(settings)
    page_headers = {
        "User-Agent": _BROWSER_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }

    try:
        async with httpx.AsyncClient(
            timeout=settings.cas_timeout_seconds,
            follow_redirects=True,
            headers=page_headers,
            transport=transport,
        ) as client:
            page = await client.get(login_url)
            page.raise_for_status()

            if not _same_origin(str(page.url), settings.cas_url):
                raise CASAuthenticationError(
                    "Halaman login CAS berada di origin yang tidak dikenal."
                )

            html = page.text
            _raise_if_captcha(html)

            parser = _LoginFormParser()
            parser.feed(html)

            if not parser.form_action or "username" not in parser.inputs:
                raise CASBrowserRequiredError(
                    "Form login CAS tidak dikenali. Gunakan login lewat jendela SSO."
                )

            action = urljoin(str(page.url), parser.form_action)
            if not _same_origin(action, settings.cas_url):
                raise CASAuthenticationError(
                    "Form login CAS mengarah ke origin yang tidak dikenal."
                )

            if "service" not in parse_qs(urlparse(action).query):
                separator = "&" if urlparse(action).query else "?"
                action = (
                    f"{action}{separator}"
                    f"{urlencode({'service': settings.effective_cas_service_url})}"
                )

            form = dict(parser.inputs)
            form["username"] = username
            form["password"] = password
            form.setdefault("_eventId", "submit")

            post_headers = {
                "User-Agent": _BROWSER_USER_AGENT,
                "Referer": str(page.url),
                "Origin": _origin(settings.cas_url),
                "Content-Type": "application/x-www-form-urlencoded",
            }

            response = await client.post(
                action,
                data=form,
                headers=post_headers,
                follow_redirects=False,
            )

            # Buang referensi password segera setelah request dikirim.
            form.pop("password", None)

            ticket = await _follow_login_response(client, settings, response)
    except httpx.HTTPStatusError as exc:
        raise CASUnavailableError(
            f"CAS mengembalikan status {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise CASUnavailableError("Tidak dapat menghubungi server CAS.") from exc

    try:
        return await validate_ticket(settings, ticket)
    except CASValidationError as exc:
        raise CASAuthenticationError("Ticket CAS tidak valid.") from exc


async def _follow_login_response(
    client: httpx.AsyncClient,
    settings: Settings,
    response: httpx.Response,
) -> str:
    for _ in range(_MAX_LOGIN_REDIRECTS):
        ticket = _extract_ticket(response.headers.get("location"), settings)
        if ticket:
            return ticket

        if response.status_code not in {301, 302, 303, 307, 308}:
            break

        location = response.headers.get("location")
        if not location:
            break

        target = urljoin(str(response.url), location)
        if _is_service_url(target, settings):
            raise CASAuthenticationError(
                "CAS mengalihkan ke service tanpa ticket."
            )
        if not _same_origin(target, settings.cas_url):
            raise CASAuthenticationError(
                "CAS mengalihkan ke origin yang tidak dikenal."
            )

        response = await client.get(
            target,
            headers={"User-Agent": _BROWSER_USER_AGENT},
            follow_redirects=False,
        )

    # CAS kadang tidak langsung redirect ke service, melainkan menampilkan
    # halaman perantara (mis. peringatan password akan kedaluwarsa) yang
    # memuat link/JS redirect ke service beserta ticket. Ambil ticket itu.
    body_ticket = _extract_ticket_from_html(response.text, settings)
    if body_ticket:
        return body_ticket

    _raise_if_captcha(response.text)

    if response.status_code in {401, 403, 429}:
        raise CASBrowserRequiredError(
            "CAS menolak permintaan dari server. Gunakan login lewat jendela SSO."
        )
    if response.status_code >= 500:
        raise CASUnavailableError(
            f"CAS mengembalikan status {response.status_code}."
        )

    message = _extract_login_error(response.text)
    if message:
        raise CASInvalidCredentialsError(message)

    parser = _LoginFormParser()
    parser.feed(response.text)
    if "password" in parser.inputs or "username" in parser.inputs:
        raise CASInvalidCredentialsError("Username atau password SSO UI salah.")

    raise CASAuthenticationError("CAS tidak mengembalikan ticket login.")


def _extract_ticket(location: str | None, settings: Settings) -> str | None:
    if not location:
        return None

    target = urljoin(settings.effective_cas_service_url, location)
    if not _is_service_url(target, settings):
        return None

    values = parse_qs(urlparse(target).query).get("ticket")
    return values[0] if values else None


def _extract_ticket_from_html(html: str, settings: Settings) -> str | None:
    """Ambil ticket dari halaman perantara CAS.

    SSO UI dapat membalas dengan halaman peringatan yang menyematkan URL
    service lengkap dengan `ticket`, baik sebagai link maupun di dalam
    JavaScript redirect. Ticket hanya diterima bila menempel pada service URL
    kita; validasi tetap dilakukan sekali ke CAS.
    """

    service = settings.effective_cas_service_url
    candidates = (html, unquote(unescape(html)))

    for text in candidates:
        pattern = (
            re.escape(service)
            + r"[^\"'<>\s]*?[?&]ticket=([^&\"'<>\s]+)"
        )
        match = re.search(pattern, text)
        if match:
            return match.group(1)

    return None


def _is_service_url(url: str, settings: Settings) -> bool:
    service = urlparse(settings.effective_cas_service_url)
    target = urlparse(url)

    return (
        target.scheme.lower() == service.scheme.lower()
        and target.netloc.lower() == service.netloc.lower()
        and target.path == service.path
    )


def _same_origin(url: str, base: str) -> bool:
    left = urlparse(url)
    right = urlparse(base)

    return (
        left.scheme.lower() == right.scheme.lower()
        and left.netloc.lower() == right.netloc.lower()
    )


def _origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _raise_if_captcha(html: str) -> None:
    lowered = html.lower()
    if any(marker in lowered for marker in _CAPTCHA_MARKERS):
        raise CASBrowserRequiredError(
            "SSO UI meminta captcha/verifikasi browser."
        )


def _extract_login_error(html: str) -> str | None:
    for match in _LOGIN_ERROR_CLASS_RE.finditer(html):
        message = _plain_text(match.group(1))
        if message:
            return message

    lowered = html.lower()
    for marker, message in (
        ("password salah", "Password salah"),
        ("username tidak ditemukan", "Username tidak ditemukan"),
        ("invalid credentials", "Username atau password salah"),
        ("authentication failed", "Autentikasi gagal"),
    ):
        if marker in lowered:
            return message

    return None


def _plain_text(fragment: str) -> str:
    text = unescape(_TAG_RE.sub(" ", fragment))
    return re.sub(r"\s+", " ", text).strip()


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
