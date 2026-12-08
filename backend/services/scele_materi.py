"""Penarik materi kuliah (slide, dokumen, rekaman, tautan) dari SCELE.

Alur:

1. Login memakai alur yang sama dengan sync Tugas (``scele._login``), sehingga
   form Moodle langsung maupun CAS SSO UI sama-sama didukung.
2. Daftar mata kuliah yang sedang berjalan diambil lewat AJAX Moodle
   ``core_course_get_enrolled_courses_by_timeline_classification`` (dipakai
   dashboard SCELE sendiri). Bila AJAX itu ditolak, tautan
   ``/course/view.php?id=`` di dashboard dipakai sebagai cadangan.
3. Halaman tiap mata kuliah di-scrape: setiap section (minggu/topik) beserta
   aktivitas materi di dalamnya (File, URL, Folder, Page, Book). Isi Folder
   ikut dijabarkan per berkas. Forum, kuis, assignment, dan label dilewati
   karena bukan materi (assignment sudah ditangani papan Tugas).

Sama seperti sync Tugas, password dan cookie SCELE hanya hidup di memori satu
request dan tidak pernah disimpan.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse

import httpx

from backend.config import Settings
from backend.services import scele as scele_core
from backend.services.scele import (
    SceleAuthError,
    SceleError,
    SceleParseError,
    SceleUnavailableError,
    extract_sesskey,
    normalize_matkul,
)

logger = logging.getLogger(__name__)

_COURSES_METHOD = "core_course_get_enrolled_courses_by_timeline_classification"
_MAX_REDIRECTS = 6
# Batas agar satu sync tidak berjalan terlalu lama / membebani SCELE.
_MAX_COURSES = 20
_MAX_SECTION_PAGES = 20
_MAX_FOLDERS = 60
_CONCURRENCY = 4

# Jenis aktivitas Moodle yang dianggap materi.
_MATERIAL_MODS = {"resource", "url", "folder", "page", "book"}

MATERI_KINDS = ("SLIDE", "DOKUMEN", "REKAMAN", "LATIHAN", "LINK", "HALAMAN")
MATERI_ROLES = ("DOSEN", "ASDOS")

_ASDOS_RE = re.compile(
    r"\b(asdos|asisten|asistensi|tutorial|tutor|lab|praktikum|"
    r"teaching assistant|ta session)\b",
    re.IGNORECASE,
)
_REKAMAN_RE = re.compile(
    r"\b(rekaman|recording|record|video|zoom|youtube|youtu\.be|"
    r"stream|kuliah daring)\b",
    re.IGNORECASE,
)
_LATIHAN_RE = re.compile(
    r"\b(latihan|latsol|soal|exercise|problem set|pset|worksheet|"
    r"lembar kerja|kuis latihan|try ?out)\b",
    re.IGNORECASE,
)
_SLIDE_RE = re.compile(r"\b(slide|slides|ppt|pptx|presentasi|deck)\b", re.IGNORECASE)
_ACCESSHIDE_SUFFIX_RE = re.compile(
    r"\s+(File|URL|Folder|Page|Halaman|Book|Buku|Berkas|Tautan)\s*$",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")

# Ikon berkas Moodle (``pix/f/<nama>``) dan ekstensi → label tipe berkas.
_ICON_FILE_TYPES = (
    ("pdf", "PDF"),
    ("powerpoint", "PPT"),
    ("document", "DOCX"),
    ("writer", "DOCX"),
    ("spreadsheet", "XLS"),
    ("calc", "XLS"),
    ("archive", "ZIP"),
    ("video", "VIDEO"),
    ("mpeg", "VIDEO"),
    ("quicktime", "VIDEO"),
    ("audio", "AUDIO"),
    ("mp3", "AUDIO"),
    ("image", "GAMBAR"),
    ("jpeg", "GAMBAR"),
    ("png", "GAMBAR"),
    ("sourcecode", "KODE"),
    ("text", "TEKS"),
)
_EXT_FILE_TYPES = {
    "pdf": "PDF",
    "ppt": "PPT",
    "pptx": "PPT",
    "odp": "PPT",
    "key": "PPT",
    "doc": "DOCX",
    "docx": "DOCX",
    "odt": "DOCX",
    "rtf": "DOCX",
    "xls": "XLS",
    "xlsx": "XLS",
    "csv": "XLS",
    "ods": "XLS",
    "zip": "ZIP",
    "rar": "ZIP",
    "7z": "ZIP",
    "tar": "ZIP",
    "gz": "ZIP",
    "mp4": "VIDEO",
    "mkv": "VIDEO",
    "mov": "VIDEO",
    "webm": "VIDEO",
    "avi": "VIDEO",
    "mp3": "AUDIO",
    "m4a": "AUDIO",
    "wav": "AUDIO",
    "png": "GAMBAR",
    "jpg": "GAMBAR",
    "jpeg": "GAMBAR",
    "gif": "GAMBAR",
    "txt": "TEKS",
    "md": "TEKS",
    "py": "KODE",
    "java": "KODE",
    "c": "KODE",
    "cpp": "KODE",
    "ipynb": "KODE",
    "js": "KODE",
    "html": "KODE",
    "circ": "KODE",
    "v": "KODE",
    "vhd": "KODE",
}


@dataclass(frozen=True)
class SceleCourse:
    id: int
    matkul: str
    url: str


@dataclass(frozen=True)
class SceleMateri:
    """Satu materi SCELE yang siap di-upsert ke tabel ``materi_items``."""

    external_id: str
    course_id: int
    matkul: str
    section: str
    section_order: int
    position: int
    title: str
    kind: str
    role: str
    module: str
    url: str
    file_type: str | None = None
    folder: str | None = None


@dataclass(frozen=True)
class SceleMateriResult:
    items: list[SceleMateri]
    # Course yang halamannya berhasil dibaca. Materi lama milik course di
    # luar daftar ini tidak dihapus saat sync (mis. course gagal di-fetch).
    synced_course_ids: set[int]
    failed_courses: list[str]


async def fetch_materi(
    settings: Settings,
    username: str,
    password: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> SceleMateriResult:
    """Login ke SCELE lalu kumpulkan seluruh materi course yang sedang berjalan."""

    if not username.strip() or not password:
        raise SceleAuthError("Username dan password SCELE wajib diisi.")
    if scele_core.BeautifulSoup is None:
        raise SceleParseError(
            "Paket beautifulsoup4 belum terpasang di backend."
        )

    headers = {
        "User-Agent": scele_core._USER_AGENT,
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
            dashboard = await scele_core._login(
                client, settings, username.strip(), password
            )
            sesskey = extract_sesskey(dashboard)
            if not sesskey:
                raise SceleAuthError(
                    "Sesi SCELE tidak terbentuk. Periksa username/password."
                )

            courses = await _fetch_courses(client, settings, sesskey, dashboard)
            return await _collect_materi(client, settings, courses)
    except httpx.HTTPStatusError as exc:
        raise SceleUnavailableError(
            f"SCELE mengembalikan status {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise SceleUnavailableError("Tidak dapat menghubungi server SCELE.") from exc


# ---------------------------------------------------------------------------
# Daftar course
# ---------------------------------------------------------------------------


async def _fetch_courses(
    client: httpx.AsyncClient,
    settings: Settings,
    sesskey: str,
    dashboard_html: str,
) -> list[SceleCourse]:
    base = settings.scele_base_url
    payload = [
        {
            "index": 0,
            "methodname": _COURSES_METHOD,
            "args": {
                "offset": 0,
                "limit": 0,
                "classification": "inprogress",
                "sort": "fullname",
            },
        }
    ]
    url = f"{base}/lib/ajax/service.php?sesskey={quote(sesskey)}&info={_COURSES_METHOD}"

    courses: list[SceleCourse] = []
    try:
        response = await client.post(
            url,
            json=payload,
            headers={
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": f"{base}/my/",
            },
        )
        if response.status_code in {401, 403}:
            raise SceleAuthError("Sesi SCELE kedaluwarsa. Coba sync lagi.")
        response.raise_for_status()
        courses = parse_courses_response(response.json(), base)
    except SceleAuthError:
        raise
    except (httpx.HTTPError, ValueError, SceleParseError) as exc:
        logger.warning("Daftar course SCELE via AJAX gagal: %s", exc)
        courses = []

    if not courses:
        courses = parse_dashboard_courses(dashboard_html, base)

    return courses[:_MAX_COURSES]


def parse_courses_response(data: Any, base_url: str) -> list[SceleCourse]:
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise SceleParseError("Balasan daftar course SCELE tidak dikenali.")
    first = data[0]
    if first.get("error"):
        raise SceleParseError(
            f"SCELE menolak daftar course: {scele_core._moodle_error_message(first)}"
        )
    body = first.get("data")
    raw = body.get("courses") if isinstance(body, dict) else None
    if not isinstance(raw, list):
        return []

    courses: list[SceleCourse] = []
    seen: set[int] = set()
    for course in raw:
        if not isinstance(course, dict):
            continue
        if course.get("hidden") is True:
            continue
        try:
            course_id = int(course.get("id"))
        except (TypeError, ValueError):
            continue
        if course_id in seen or course_id <= 1:
            continue
        seen.add(course_id)
        name = course.get("fullname") or course.get("shortname") or f"Course {course_id}"
        courses.append(
            SceleCourse(
                id=course_id,
                matkul=normalize_matkul(name),
                url=f"{base_url}/course/view.php?id={course_id}",
            )
        )
    return courses


def parse_dashboard_courses(html: str, base_url: str) -> list[SceleCourse]:
    """Cadangan: ambil tautan course dari navigasi dashboard SCELE."""

    soup = scele_core.BeautifulSoup(html, "html.parser")
    courses: list[SceleCourse] = []
    seen: set[int] = set()
    for anchor in soup.find_all("a", href=True):
        href = urljoin(base_url + "/", str(anchor["href"]))
        if not _same_host(href, base_url):
            continue
        parsed = urlparse(href)
        if parsed.path.rstrip("/") != "/course/view.php":
            continue
        query = parse_qs(parsed.query)
        if "section" in query:
            continue
        try:
            course_id = int(query.get("id", [""])[0])
        except ValueError:
            continue
        if course_id in seen or course_id <= 1:
            continue
        name = _text(anchor)
        if not name:
            continue
        seen.add(course_id)
        courses.append(
            SceleCourse(
                id=course_id,
                matkul=normalize_matkul(name),
                url=f"{base_url}/course/view.php?id={course_id}",
            )
        )
    return courses


# ---------------------------------------------------------------------------
# Isi course
# ---------------------------------------------------------------------------


async def _collect_materi(
    client: httpx.AsyncClient,
    settings: Settings,
    courses: list[SceleCourse],
) -> SceleMateriResult:
    semaphore = asyncio.Semaphore(_CONCURRENCY)
    folder_budget = [_MAX_FOLDERS]

    async def get(url: str) -> httpx.Response:
        async with semaphore:
            return await client.get(url)

    async def one(course: SceleCourse) -> tuple[SceleCourse, list[SceleMateri] | None]:
        try:
            items = await _course_materi(get, settings, course, folder_budget)
            return course, items
        except SceleAuthError:
            raise
        except (SceleError, httpx.HTTPError) as exc:
            logger.warning("Materi course SCELE %s gagal dibaca: %s", course.id, exc)
            return course, None

    results = await asyncio.gather(*(one(course) for course in courses))

    items: list[SceleMateri] = []
    synced: set[int] = set()
    failed: list[str] = []
    for course, course_items in results:
        if course_items is None:
            failed.append(course.matkul)
            continue
        synced.add(course.id)
        items.extend(course_items)

    return SceleMateriResult(items=items, synced_course_ids=synced, failed_courses=failed)


async def _course_materi(
    get,
    settings: Settings,
    course: SceleCourse,
    folder_budget: list[int],
) -> list[SceleMateri]:
    response = await get(course.url)
    _ensure_course_page(response, settings)
    page = parse_course_page(response.text, settings.scele_base_url)

    sections = list(page.sections)
    # Format "satu section per halaman": halaman utama hanya berisi ringkasan
    # section, jadi tiap halaman section perlu dibuka.
    if page.section_links and not any(section.modules for section in sections):
        sections = []
        for section_url in page.section_links[:_MAX_SECTION_PAGES]:
            section_response = await get(section_url)
            _ensure_course_page(section_response, settings)
            sub = parse_course_page(section_response.text, settings.scele_base_url)
            sections.extend(s for s in sub.sections if s.modules)

    items: list[SceleMateri] = []
    position = 0
    seen: set[str] = set()
    for section in sections:
        for module in section.modules:
            if module.cmid in seen:
                continue
            seen.add(module.cmid)
            context = f"{section.title} {module.title}"
            if module.mod == "folder":
                files = list(module.inline_files)
                if not files and module.url and folder_budget[0] > 0:
                    folder_budget[0] -= 1
                    files = await _folder_files(get, settings, module.url)
                if files:
                    for name, file_url in files:
                        position += 1
                        file_type = _file_type_from_name(name)
                        items.append(
                            SceleMateri(
                                external_id=_file_external_id(module.cmid, file_url),
                                course_id=course.id,
                                matkul=course.matkul,
                                section=section.title,
                                section_order=section.order,
                                position=position,
                                title=name[:200],
                                kind=classify_kind(
                                    "resource",
                                    f"{module.title} {name}",
                                    file_type,
                                    section.title,
                                ),
                                role=classify_role(context),
                                module="folder",
                                url=file_url,
                                file_type=file_type,
                                folder=module.title[:200],
                            )
                        )
                    continue
            if not module.url:
                continue
            position += 1
            items.append(
                SceleMateri(
                    external_id=f"scele:mod:{course.id}:{module.cmid}",
                    course_id=course.id,
                    matkul=course.matkul,
                    section=section.title,
                    section_order=section.order,
                    position=position,
                    title=module.title[:200],
                    kind=classify_kind(
                        module.mod, module.title, module.file_type, section.title
                    ),
                    role=classify_role(context),
                    module=module.mod,
                    url=module.url,
                    file_type=module.file_type,
                )
            )
    return items


async def _folder_files(get, settings: Settings, folder_url: str) -> list[tuple[str, str]]:
    try:
        response = await get(folder_url)
    except httpx.HTTPError as exc:
        logger.warning("Folder SCELE gagal dibuka: %s", exc)
        return []
    if not _is_scele_page(response, settings) or response.status_code >= 400:
        return []
    return parse_folder_page(response.text, settings.scele_base_url)


def _ensure_course_page(response: httpx.Response, settings: Settings) -> None:
    if not _is_scele_page(response, settings):
        raise SceleUnavailableError("SCELE mengalihkan ke host yang tidak dikenal.")
    path = urlparse(str(response.url)).path
    if "/login" in path:
        raise SceleAuthError("Sesi SCELE berakhir saat membaca course.")
    if response.status_code >= 400:
        raise SceleUnavailableError(
            f"Course SCELE membalas status {response.status_code}."
        )


@dataclass(frozen=True)
class _Module:
    cmid: str
    mod: str
    title: str
    url: str
    file_type: str | None
    # Folder yang ditampilkan langsung di halaman course (tanpa view.php).
    inline_files: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class _Section:
    order: int
    title: str
    modules: tuple[_Module, ...]


@dataclass(frozen=True)
class _CoursePage:
    sections: tuple[_Section, ...]
    section_links: tuple[str, ...]


def parse_course_page(html: str, base_url: str) -> _CoursePage:
    """Ambil section dan aktivitas materi dari halaman ``course/view.php``."""

    soup = scele_core.BeautifulSoup(html, "html.parser")
    section_nodes = [
        node
        for node in soup.find_all("li")
        if _has_class(node, "section") and str(node.get("id") or "").startswith("section-")
    ]

    sections: list[_Section] = []
    for index, node in enumerate(section_nodes):
        order = _section_number(node, index)
        title = _section_title(node) or ("Umum" if order == 0 else f"Section {order}")
        modules = tuple(
            module
            for module in (
                _parse_module(activity, base_url)
                for activity in node.find_all("li")
                if _has_class(activity, "activity")
            )
            if module is not None
        )
        sections.append(_Section(order=order, title=title[:160], modules=modules))

    if not section_nodes:
        # Format tanpa <li class="section">: perlakukan seluruh halaman
        # sebagai satu section.
        modules = tuple(
            module
            for module in (
                _parse_module(activity, base_url)
                for activity in soup.find_all("li")
                if _has_class(activity, "activity")
            )
            if module is not None
        )
        if modules:
            sections.append(_Section(order=0, title="Umum", modules=modules))

    section_links: list[str] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = urljoin(base_url + "/", str(anchor["href"]))
        parsed = urlparse(href)
        if not _same_host(href, base_url) or parsed.path.rstrip("/") != "/course/view.php":
            continue
        query = parse_qs(parsed.query)
        if "section" not in query or "id" not in query:
            continue
        clean = f"{base_url}/course/view.php?id={query['id'][0]}&section={query['section'][0]}"
        if clean not in seen:
            seen.add(clean)
            section_links.append(clean)

    return _CoursePage(sections=tuple(sections), section_links=tuple(section_links))


def _parse_module(node: Any, base_url: str) -> _Module | None:
    mod = _module_name(node)
    if mod not in _MATERIAL_MODS:
        return None

    anchor = None
    for candidate in node.find_all("a", href=True):
        href = str(candidate["href"])
        if f"/mod/{mod}/view.php" in href:
            anchor = candidate
            break
    if anchor is None:
        if mod == "folder":
            files = tuple(parse_folder_page(str(node), base_url))
            node_id = str(node.get("id") or "").removeprefix("module-")
            if files and node_id:
                folder_title = _text(node.find(class_="instancename")) or "Folder"
                return _Module(
                    cmid=node_id,
                    mod=mod,
                    title=_ACCESSHIDE_SUFFIX_RE.sub("", folder_title).strip(),
                    url="",
                    file_type=None,
                    inline_files=files,
                )
        # Aktivitas tersembunyi/terbatas tidak punya tautan: lewati.
        return None

    url = urljoin(base_url + "/", str(anchor["href"]))
    if not _same_host(url, base_url):
        return None
    cmid = parse_qs(urlparse(url).query).get("id", [""])[0]
    if not cmid:
        node_id = str(node.get("id") or "")
        cmid = node_id.removeprefix("module-")
    if not cmid:
        return None

    title_node = anchor.find(class_="instancename") or anchor
    for hidden in title_node.find_all(class_="accesshide"):
        hidden.decompose()
    title = _text(title_node)
    title = _ACCESSHIDE_SUFFIX_RE.sub("", title).strip() or "Materi SCELE"

    file_type = None
    if mod == "resource":
        icon = node.find("img")
        file_type = _file_type_from_icon(str(icon.get("src") or "")) if icon else None
        if file_type is None:
            details = node.find(class_="resourcelinkdetails")
            if details:
                file_type = _file_type_from_details(_text(details))

    return _Module(cmid=cmid, mod=mod, title=title, url=url, file_type=file_type)


def parse_folder_page(html: str, base_url: str) -> list[tuple[str, str]]:
    """Daftar (nama berkas, URL unduh) dari halaman ``mod/folder/view.php``."""

    soup = scele_core.BeautifulSoup(html, "html.parser")
    files: list[tuple[str, str]] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = urljoin(base_url + "/", str(anchor["href"]))
        if not _same_host(href, base_url) or "/pluginfile.php/" not in href:
            continue
        if "mod_folder/content" not in href:
            continue
        clean = href.split("?", 1)[0]
        if clean in seen:
            continue
        seen.add(clean)
        name_node = anchor.find(class_="fp-filename")
        name = _text(name_node) if name_node else _text(anchor)
        if not name:
            name = unquote(clean.rsplit("/", 1)[-1])
        files.append((name, clean))
    return files


# ---------------------------------------------------------------------------
# Klasifikasi
# ---------------------------------------------------------------------------


def classify_role(text: str) -> str:
    """DOSEN kecuali section/judul jelas menyebut asdos/tutorial/lab."""

    return "ASDOS" if _ASDOS_RE.search(text) else "DOSEN"


def classify_kind(
    module: str,
    title: str,
    file_type: str | None,
    section: str = "",
) -> str:
    """Kategori materi: judul & tipe berkas dulu, nama section sebagai cadangan."""

    if file_type in {"VIDEO", "AUDIO"} or _REKAMAN_RE.search(title):
        return "REKAMAN"
    if _LATIHAN_RE.search(title):
        return "LATIHAN"
    if file_type == "PPT" or _SLIDE_RE.search(title):
        return "SLIDE"
    if _REKAMAN_RE.search(section):
        return "REKAMAN"
    if _LATIHAN_RE.search(section):
        return "LATIHAN"
    if _SLIDE_RE.search(section):
        return "SLIDE"
    if module == "url":
        return "LINK"
    if module in {"page", "book"}:
        return "HALAMAN"
    return "DOKUMEN"


def _file_type_from_icon(src: str) -> str | None:
    match = re.search(r"/f/([a-z0-9_-]+)", src.lower())
    if not match:
        return None
    name = match.group(1)
    for key, label in _ICON_FILE_TYPES:
        if name.startswith(key):
            return label
    return None


def _file_type_from_details(text: str) -> str | None:
    lowered = text.lower()
    for key, label in (
        ("pdf", "PDF"),
        ("powerpoint", "PPT"),
        ("presentation", "PPT"),
        ("word", "DOCX"),
        ("spreadsheet", "XLS"),
        ("excel", "XLS"),
        ("zip", "ZIP"),
        ("archive", "ZIP"),
        ("video", "VIDEO"),
        ("audio", "AUDIO"),
        ("image", "GAMBAR"),
        ("text", "TEKS"),
    ):
        if key in lowered:
            return label
    return None


def _file_type_from_name(name: str) -> str | None:
    if "." not in name:
        return None
    return _EXT_FILE_TYPES.get(name.rsplit(".", 1)[-1].lower())


def _file_external_id(cmid: str, file_url: str) -> str:
    path = urlparse(file_url).path
    digest = hashlib.sha1(path.encode("utf-8")).hexdigest()[:16]
    return f"scele:file:{cmid}:{digest}"


# ---------------------------------------------------------------------------
# Utilitas HTML
# ---------------------------------------------------------------------------


def _has_class(node: Any, name: str) -> bool:
    classes = node.get("class") or []
    return name in classes


def _module_name(node: Any) -> str:
    for cls in node.get("class") or []:
        if cls.startswith("modtype_"):
            return cls.removeprefix("modtype_")
    return ""


def _section_number(node: Any, index: int) -> int:
    match = re.match(r"section-(\d+)", str(node.get("id") or ""))
    if match:
        return int(match.group(1))
    value = node.get("data-number")
    try:
        return int(value) if value is not None else index
    except (TypeError, ValueError):
        return index


def _section_title(node: Any) -> str:
    heading = node.find(class_="sectionname")
    if heading is not None:
        text = _text(heading)
        if text:
            return text
    label = node.get("aria-label")
    return _WHITESPACE_RE.sub(" ", str(label)).strip() if label else ""


def _text(node: Any) -> str:
    if node is None:
        return ""
    return _WHITESPACE_RE.sub(" ", node.get_text(" ", strip=True)).strip()


def _same_host(url: str, base_url: str) -> bool:
    return (urlparse(url).hostname or "").lower() == (
        urlparse(base_url).hostname or ""
    ).lower()


def _is_scele_page(response: httpx.Response, settings: Settings) -> bool:
    return _same_host(str(response.url), settings.scele_base_url)


# ---------------------------------------------------------------------------
# Unduh materi terpilih (untuk disalin ke Source)
# ---------------------------------------------------------------------------

MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
_FILENAME_STAR_RE = re.compile(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)")
_FILENAME_RE = re.compile(r'filename\s*=\s*"?([^";]+)"?')


@dataclass(frozen=True)
class DownloadRequest:
    key: int
    module: str
    url: str
    title: str


@dataclass(frozen=True)
class Download:
    key: int
    filename: str | None = None
    mime: str | None = None
    data: bytes | None = None
    # Untuk mod_page: isi halaman sebagai teks.
    text: str | None = None
    error: str | None = None


class _TooLarge(Exception):
    pass


async def download_materi(
    settings: Settings,
    username: str,
    password: str,
    requests: list[DownloadRequest],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[Download]:
    """Login sekali ke SCELE lalu unduh materi yang dipilih pengguna.

    Kegagalan satu materi dikembalikan sebagai ``Download.error`` tanpa
    menggagalkan yang lain; kegagalan login tetap dilempar.
    """

    if not username.strip() or not password:
        raise SceleAuthError("Username dan password SCELE wajib diisi.")
    if scele_core.BeautifulSoup is None:
        raise SceleParseError("Paket beautifulsoup4 belum terpasang di backend.")

    headers = {
        "User-Agent": scele_core._USER_AGENT,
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
            await scele_core._login(client, settings, username.strip(), password)
            results: list[Download] = []
            for request in requests:
                try:
                    results.append(await _download_one(client, settings, request))
                except SceleAuthError:
                    raise
                except _TooLarge:
                    results.append(
                        Download(key=request.key, error="Ukuran berkas lebih dari 25 MB.")
                    )
                except (SceleError, httpx.HTTPError) as exc:
                    logger.warning("Unduh materi SCELE gagal: %s", exc)
                    results.append(
                        Download(key=request.key, error="Berkas tidak bisa diunduh dari SCELE.")
                    )
            return results
    except httpx.HTTPError as exc:
        raise SceleUnavailableError("Tidak dapat menghubungi server SCELE.") from exc


async def _download_one(
    client: httpx.AsyncClient,
    settings: Settings,
    request: DownloadRequest,
) -> Download:
    base = settings.scele_base_url
    if not _same_host(request.url, base):
        return Download(key=request.key, error="Tautan materi bukan dari SCELE.")

    if request.module == "page":
        response = await client.get(request.url)
        _ensure_course_page(response, settings)
        text = parse_page_text(response.text)
        if not text:
            return Download(key=request.key, error="Halaman SCELE kosong.")
        return Download(key=request.key, text=text)

    if request.module not in {"resource", "folder"}:
        return Download(
            key=request.key,
            error="Hanya berkas dan halaman yang bisa disimpan ke Source.",
        )

    url = request.url
    if request.module == "resource":
        url += ("&" if "?" in url else "?") + "redirect=1"
    else:
        url += ("&" if "?" in url else "?") + "forcedownload=1"

    download = await _fetch_file(client, settings, url, request.key)
    if download is not None:
        return download

    # Resource yang ditampilkan "embed"/"popup": cari tautan berkasnya.
    page = await client.get(request.url)
    _ensure_course_page(page, settings)
    file_url = _pluginfile_link(page.text, base)
    if file_url:
        download = await _fetch_file(client, settings, file_url, request.key)
        if download is not None:
            return download
    return Download(key=request.key, error="Berkas tidak ditemukan di halaman SCELE.")


async def _fetch_file(
    client: httpx.AsyncClient,
    settings: Settings,
    url: str,
    key: int,
) -> Download | None:
    """Unduh ``url``; ``None`` bila balasannya halaman HTML, bukan berkas."""

    async with client.stream("GET", url) as response:
        if not _is_scele_page(response, settings):
            raise SceleUnavailableError("SCELE mengalihkan ke host yang tidak dikenal.")
        if "/login" in urlparse(str(response.url)).path:
            raise SceleAuthError("Sesi SCELE berakhir saat mengunduh berkas.")
        if response.status_code >= 400:
            raise SceleUnavailableError(f"SCELE membalas status {response.status_code}.")
        mime = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
        if mime == "text/html":
            await response.aread()
            return None
        declared = response.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_DOWNLOAD_BYTES:
            raise _TooLarge()
        chunks: list[bytes] = []
        size = 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > MAX_DOWNLOAD_BYTES:
                raise _TooLarge()
            chunks.append(chunk)
        filename = _filename_from(response)
    return Download(
        key=key,
        filename=filename,
        mime=mime or "application/octet-stream",
        data=b"".join(chunks),
    )


def _filename_from(response: httpx.Response) -> str:
    disposition = response.headers.get("content-disposition") or ""
    match = _FILENAME_STAR_RE.search(disposition)
    if match:
        return unquote(match.group(1)).strip()[:200] or "materi"
    match = _FILENAME_RE.search(disposition)
    if match:
        return match.group(1).strip()[:200] or "materi"
    name = unquote(urlparse(str(response.url)).path.rsplit("/", 1)[-1])
    return name[:200] or "materi"


def _pluginfile_link(html: str, base_url: str) -> str | None:
    soup = scele_core.BeautifulSoup(html, "html.parser")
    for tag, attr in (("a", "href"), ("object", "data"), ("iframe", "src"), ("embed", "src")):
        for node in soup.find_all(tag):
            value = node.get(attr)
            if not value:
                continue
            url = urljoin(base_url + "/", str(value))
            if _same_host(url, base_url) and "/pluginfile.php/" in url and "mod_resource/content" in url:
                return url
    return None


def parse_page_text(html: str) -> str:
    """Teks isi utama halaman ``mod/page`` (tanpa navigasi)."""

    soup = scele_core.BeautifulSoup(html, "html.parser")
    main = (
        soup.select_one("#region-main [role=main]")
        or soup.select_one("[role=main]")
        or soup.select_one("#region-main")
        or soup.body
    )
    if main is None:
        return ""
    for node in main.select("script, style, nav, .activity-navigation, .modified"):
        node.decompose()
    lines = [
        _WHITESPACE_RE.sub(" ", line).strip()
        for line in main.get_text("\n", strip=True).splitlines()
    ]
    return "\n".join(line for line in lines if line)[:200_000]


# ---------------------------------------------------------------------------
# Data contoh
# ---------------------------------------------------------------------------


def mock_materi(base_url: str = "https://scele.cs.ui.ac.id") -> SceleMateriResult:
    """Materi contoh untuk pengembangan lokal tanpa menghubungi SCELE."""

    samples = (
        (101, "KALKULUS 1", "Minggu 1: Limit", "Slide Limit & Kekontinuan", "resource", "PPT"),
        (101, "KALKULUS 1", "Minggu 1: Limit", "Rekaman Kuliah Minggu 1", "url", None),
        (101, "KALKULUS 1", "Asistensi", "Latihan Soal Asistensi 1", "resource", "PDF"),
        (102, "PENGANTAR SISTEM DIGITAL", "Minggu 7: Sequential Logic", "Slide Flip-Flop", "resource", "PDF"),
        (102, "PENGANTAR SISTEM DIGITAL", "Lab", "Modul Lab Logisim", "resource", "PDF"),
        (103, "DASAR-DASAR PEMROGRAMAN 1", "Minggu 8: Rekursi", "Catatan Rekursi", "page", None),
        (103, "DASAR-DASAR PEMROGRAMAN 1", "Tutorial", "Soal Tutorial 8", "resource", "PDF"),
    )
    items: list[SceleMateri] = []
    for position, (course_id, matkul, section, title, mod, file_type) in enumerate(samples, 1):
        items.append(
            SceleMateri(
                external_id=f"scele:mock:{course_id}:{position}",
                course_id=course_id,
                matkul=matkul,
                section=section,
                section_order=position,
                position=position,
                title=title,
                kind=classify_kind(mod, title, file_type, section),
                role=classify_role(f"{section} {title}"),
                module=mod,
                url=f"{base_url}/mod/{mod}/view.php?id={9000 + position}",
                file_type=file_type,
            )
        )
    return SceleMateriResult(
        items=items,
        synced_course_ids={item.course_id for item in items},
        failed_courses=[],
    )
