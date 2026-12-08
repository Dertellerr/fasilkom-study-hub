"""Test sinkronisasi Materi Dosen / Asdos dari SCELE."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.config import Settings, get_settings
from backend.db import get_engine
from backend.main import app
from backend.models.materi import MateriItem
from backend.models.scele_link import SceleLink
from backend.routers import materi as materi_router
from backend.services.scele import SceleAuthError
from backend.services.scele_materi import (
    SceleMateri,
    SceleMateriResult,
    classify_kind,
    classify_role,
    fetch_materi,
    parse_course_page,
    parse_folder_page,
)

BASE = "https://scele.test"


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "auth_mode": "mock",
        "environment": "development",
        "session_secret": "x" * 48,
        "public_app_url": "http://localhost:3000",
        "scele_mode": "mock",
    }
    values.update(overrides)
    return Settings(**values)


def _login(client: TestClient, username: str = "budi.santoso") -> None:
    response = client.post(
        "/api/auth/mock/login",
        json={"username": username, "password": "apa-saja"},
    )
    assert response.status_code == 200


# Potongan halaman course Moodle 3.11 (format Topics, tema Boost).
COURSE_HTML = f"""
<html><body>
<ul class="topics">
  <li id="section-0" class="section main clearfix" aria-label="General">
    <div class="content">
      <h3 class="sectionname"><span><a href="{BASE}/course/view.php?id=7#section-0">General</a></span></h3>
      <ul class="section img-text">
        <li class="activity forum modtype_forum" id="module-1">
          <a class="aalink" href="{BASE}/mod/forum/view.php?id=1"><span class="instancename">Announcements<span class="accesshide"> Forum</span></span></a>
        </li>
        <li class="activity resource modtype_resource" id="module-11">
          <a class="aalink" href="{BASE}/mod/resource/view.php?id=11">
            <img src="{BASE}/theme/image.php/boost/core/1/f/pdf-24" class="iconlarge activityicon">
            <span class="instancename">Silabus<span class="accesshide "> File</span></span></a>
        </li>
      </ul>
    </div>
  </li>
  <li id="section-1" class="section main clearfix" aria-label="Minggu 1: Limit">
    <div class="content">
      <h3 class="sectionname"><span>Minggu 1: Limit</span></h3>
      <ul class="section img-text">
        <li class="activity resource modtype_resource" id="module-12">
          <a class="aalink" href="{BASE}/mod/resource/view.php?id=12">
            <img src="{BASE}/theme/image.php/boost/core/1/f/powerpoint-24" class="iconlarge activityicon">
            <span class="instancename">Pertemuan 1<span class="accesshide "> File</span></span></a>
        </li>
        <li class="activity url modtype_url" id="module-13">
          <a class="aalink" href="{BASE}/mod/url/view.php?id=13"><span class="instancename">Rekaman Kuliah 1<span class="accesshide "> URL</span></span></a>
        </li>
        <li class="activity assign modtype_assign" id="module-14">
          <a class="aalink" href="{BASE}/mod/assign/view.php?id=14"><span class="instancename">Tugas 1</span></a>
        </li>
        <li class="activity label modtype_label" id="module-15"><div>Catatan dosen</div></li>
        <li class="activity resource modtype_resource" id="module-16">
          <div class="dimmed"><span class="instancename">Kunci (belum dibuka)</span></div>
        </li>
      </ul>
    </div>
  </li>
  <li id="section-2" class="section main clearfix" aria-label="Asistensi">
    <div class="content">
      <h3 class="sectionname"><span>Asistensi</span></h3>
      <ul class="section img-text">
        <li class="activity folder modtype_folder" id="module-17">
          <a class="aalink" href="{BASE}/mod/folder/view.php?id=17"><span class="instancename">Bahan Asdos<span class="accesshide "> Folder</span></span></a>
        </li>
        <li class="activity page modtype_page" id="module-18">
          <a class="aalink" href="{BASE}/mod/page/view.php?id=18"><span class="instancename">Info Asistensi</span></a>
        </li>
      </ul>
    </div>
  </li>
</ul>
</body></html>
"""

FOLDER_HTML = f"""
<html><body><div class="foldertree"><ul>
  <li><span class="fp-filename-icon"><a href="{BASE}/pluginfile.php/99/mod_folder/content/0/Latsol%201.pdf?forcedownload=1">
    <span class="fp-icon"><img src="x"></span><span class="fp-filename">Latsol 1.pdf</span></a></span></li>
  <li><span class="fp-filename-icon"><a href="{BASE}/pluginfile.php/99/mod_folder/content/0/Kunci.docx?forcedownload=1">
    <span class="fp-filename">Kunci.docx</span></a></span></li>
  <li><a href="https://evil.test/pluginfile.php/99/mod_folder/content/0/x.pdf">asing</a></li>
</ul></div></body></html>
"""

DASHBOARD = (
    '<html><body><script>M.cfg = {"wwwroot":"https://scele.test",'
    '"sesskey":"sesskey-123"};</script></body></html>'
)
LOGIN_PAGE = (
    '<html><body><form action="https://scele.test/login/index.php" method="post">'
    '<input type="hidden" name="logintoken" value="tok-1">'
    '<input type="text" name="username"><input type="password" name="password">'
    "</form></body></html>"
)


def test_parse_course_page_keeps_only_materials() -> None:
    page = parse_course_page(COURSE_HTML, BASE)

    titles = [(s.title, [(m.mod, m.title) for m in s.modules]) for s in page.sections]
    assert titles == [
        ("General", [("resource", "Silabus")]),
        (
            "Minggu 1: Limit",
            [("resource", "Pertemuan 1"), ("url", "Rekaman Kuliah 1")],
        ),
        ("Asistensi", [("folder", "Bahan Asdos"), ("page", "Info Asistensi")]),
    ]
    first = page.sections[1].modules[0]
    assert first.cmid == "12"
    assert first.file_type == "PPT"
    assert page.sections[0].modules[0].file_type == "PDF"


def test_parse_folder_page_lists_files_on_scele_only() -> None:
    files = parse_folder_page(FOLDER_HTML, BASE)

    assert files == [
        ("Latsol 1.pdf", f"{BASE}/pluginfile.php/99/mod_folder/content/0/Latsol%201.pdf"),
        ("Kunci.docx", f"{BASE}/pluginfile.php/99/mod_folder/content/0/Kunci.docx"),
    ]


def test_classifiers() -> None:
    assert classify_role("Asistensi Latsol 1") == "ASDOS"
    assert classify_role("Minggu 1 Pertemuan 1") == "DOSEN"
    assert classify_kind("resource", "Pertemuan 1", "PPT") == "SLIDE"
    assert classify_kind("url", "Rekaman Kuliah 1", None) == "REKAMAN"
    assert classify_kind("resource", "Latsol 1.pdf", "PDF") == "LATIHAN"
    assert classify_kind("url", "Referensi", None) == "LINK"
    assert classify_kind("page", "Info", None) == "HALAMAN"
    assert classify_kind("resource", "Bab 2", "PDF", "Video Pembelajaran") == "REKAMAN"
    assert classify_kind("resource", "Silabus", "PDF") == "DOKUMEN"


def _handler(*, courses_error: bool = False):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host != "scele.test":
            return httpx.Response(599)
        path = request.url.path
        if path == "/login/index.php" and request.method == "GET":
            return httpx.Response(200, text=LOGIN_PAGE)
        if path == "/login/index.php" and request.method == "POST":
            assert "password=rahasia" in request.content.decode()
            return httpx.Response(
                303,
                headers={
                    "Location": f"{BASE}/my/",
                    "Set-Cookie": "MoodleSession=abc; Path=/; HttpOnly",
                },
            )
        if path == "/my/":
            extra = (
                f'<a href="{BASE}/course/view.php?id=7">CSGE601020 - Kalkulus 1</a>'
                if courses_error
                else ""
            )
            return httpx.Response(200, text=DASHBOARD.replace("</body>", extra + "</body>"))
        if path == "/lib/ajax/service.php":
            payload = json.loads(request.content)
            assert payload[0]["methodname"] == (
                "core_course_get_enrolled_courses_by_timeline_classification"
            )
            if courses_error:
                return httpx.Response(
                    200,
                    json=[{"error": True, "exception": {"message": "ditolak"}}],
                )
            return httpx.Response(
                200,
                json=[
                    {
                        "error": False,
                        "data": {
                            "courses": [
                                {"id": 7, "fullname": "CSGE601020 - Kalkulus 1"},
                                {"id": 8, "fullname": "CSGE601021 - Matkul Rusak"},
                            ]
                        },
                    }
                ],
            )
        if path == "/course/view.php":
            if request.url.params.get("id") == "8":
                return httpx.Response(500)
            return httpx.Response(200, text=COURSE_HTML)
        if path == "/mod/folder/view.php":
            return httpx.Response(200, text=FOLDER_HTML)
        return httpx.Response(404)

    return handler


def _fetch(**kwargs: object) -> SceleMateriResult:
    return asyncio.run(
        fetch_materi(
            _settings(scele_mode="live", scele_base_url=BASE, scele_timeout_seconds=5),
            "budi.santoso",
            "rahasia",
            transport=httpx.MockTransport(_handler(**kwargs)),
        )
    )


def test_fetch_materi_collects_courses_sections_and_folders() -> None:
    result = _fetch()

    assert result.synced_course_ids == {7}
    assert result.failed_courses == ["MATKUL RUSAK"]
    summary = [(i.matkul, i.section, i.title, i.kind, i.role) for i in result.items]
    assert summary == [
        ("KALKULUS 1", "General", "Silabus", "DOKUMEN", "DOSEN"),
        ("KALKULUS 1", "Minggu 1: Limit", "Pertemuan 1", "SLIDE", "DOSEN"),
        ("KALKULUS 1", "Minggu 1: Limit", "Rekaman Kuliah 1", "REKAMAN", "DOSEN"),
        ("KALKULUS 1", "Asistensi", "Latsol 1.pdf", "LATIHAN", "ASDOS"),
        ("KALKULUS 1", "Asistensi", "Kunci.docx", "DOKUMEN", "ASDOS"),
        ("KALKULUS 1", "Asistensi", "Info Asistensi", "HALAMAN", "ASDOS"),
    ]
    folder_files = [i for i in result.items if i.module == "folder"]
    assert {i.folder for i in folder_files} == {"Bahan Asdos"}
    assert folder_files[0].file_type == "PDF"
    assert len({i.external_id for i in result.items}) == len(result.items)


def test_fetch_materi_falls_back_to_dashboard_links() -> None:
    result = _fetch(courses_error=True)

    assert result.synced_course_ids == {7}
    assert len(result.items) == 6


@pytest.fixture()
def client():
    app.dependency_overrides[get_settings] = lambda: _settings()
    try:
        with TestClient(app) as test_client:
            with get_engine().begin() as connection:
                connection.execute(delete(MateriItem))
                connection.execute(delete(SceleLink))
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_materi_requires_login(client: TestClient) -> None:
    assert client.get("/api/materi").status_code == 401
    assert client.post("/api/materi/sync-scele", json={}).status_code == 401


def test_sync_mock_then_mark_done_and_resync(client: TestClient) -> None:
    _login(client)

    first = client.post("/api/materi/sync-scele", json={})
    assert first.status_code == 200
    body = first.json()
    assert body["mock"] is True
    assert body["created"] == len(body["items"]) > 0
    assert body["lastSyncedAt"]

    item = body["items"][0]
    patched = client.patch(f"/api/materi/{item['id']}", json={"done": True})
    assert patched.status_code == 200
    assert patched.json()["item"]["done"] is True

    second = client.post("/api/materi/sync-scele", json={}).json()
    assert second["created"] == 0
    assert second["updated"] == len(second["items"])
    kept = next(i for i in second["items"] if i["id"] == item["id"])
    assert kept["done"] is True


def test_sync_removes_deleted_materi_only_for_synced_courses(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(scele_mode="live")
    _login(client)

    def make(course_id: int, key: str) -> SceleMateri:
        return SceleMateri(
            external_id=f"scele:mod:{course_id}:{key}",
            course_id=course_id,
            matkul=f"MK {course_id}",
            section="S",
            section_order=1,
            position=1,
            title=key,
            kind="DOKUMEN",
            role="DOSEN",
            module="resource",
            url=f"{BASE}/mod/resource/view.php?id={key}",
        )

    results = iter(
        [
            SceleMateriResult([make(1, "a"), make(1, "b"), make(2, "c")], {1, 2}, []),
            # Course 2 gagal dibaca: materinya tidak boleh ikut terhapus.
            SceleMateriResult([make(1, "a")], {1}, ["MK 2"]),
        ]
    )

    async def fake(*args: object, **kwargs: object) -> SceleMateriResult:
        return next(results)

    monkeypatch.setattr(materi_router, "fetch_materi", fake)

    client.post("/api/materi/sync-scele", json={"password": "x"})
    second = client.post("/api/materi/sync-scele", json={"password": "x"}).json()

    assert second["removed"] == 1
    assert second["failedCourses"] == ["MK 2"]
    assert sorted(i["title"] for i in second["items"]) == ["a", "c"]


def test_sync_requires_password_in_live_mode(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(scele_mode="live")
    _login(client)

    response = client.post("/api/materi/sync-scele", json={})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "scele_password_required"


def test_sync_maps_invalid_credentials(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_settings] = lambda: _settings(scele_mode="live")
    _login(client)

    async def reject(*args: object, **kwargs: object):
        raise SceleAuthError("ditolak")

    monkeypatch.setattr(materi_router, "fetch_materi", reject)

    response = client.post("/api/materi/sync-scele", json={"password": "salah"})

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "scele_invalid_credentials"


def test_materi_is_scoped_per_account(client: TestClient) -> None:
    _login(client, "budi.santoso")
    item_id = client.post("/api/materi/sync-scele", json={}).json()["items"][0]["id"]

    client.post("/api/auth/logout")
    _login(client, "siti.aminah")

    assert client.get("/api/materi").json()["items"] == []
    assert client.patch(f"/api/materi/{item_id}", json={"done": True}).status_code == 404


# ---------------------------------------------------------------------------
# Simpan materi ke Source (sub SCELE)
# ---------------------------------------------------------------------------

from backend.models.source import SourceItem  # noqa: E402
from backend.services.scele_materi import (  # noqa: E402
    Download,
    DownloadRequest,
    download_materi,
)

PDF_BYTES = b"%PDF-1.4\n%fake\n"


def _download_handler(request: httpx.Request) -> httpx.Response:
    base = _handler()
    path = request.url.path
    if path == "/mod/resource/view.php":
        if request.url.params.get("id") == "12":
            assert request.url.params.get("redirect") == "1"
            return httpx.Response(
                303, headers={"Location": f"{BASE}/pluginfile.php/5/mod_resource/content/1/Slide%201.pdf"}
            )
        # Resource "embed": halaman HTML berisi tautan berkas.
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text=f'<html><body><object data="{BASE}/pluginfile.php/6/mod_resource/content/1/Silabus.pdf"></object></body></html>',
        )
    if path.startswith("/pluginfile.php/"):
        return httpx.Response(
            200,
            headers={
                "content-type": "application/pdf",
                "content-disposition": "inline; filename=\"" + path.rsplit("/", 1)[-1].replace("%20", " ") + "\"",
            },
            content=PDF_BYTES,
        )
    if path == "/mod/page/view.php":
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text='<html><body><nav>menu</nav><div id="region-main"><div role="main"><h2>Info</h2><p>Asistensi tiap Jumat.</p></div></div></body></html>',
        )
    return base(request)


def test_download_materi_resource_embed_and_page() -> None:
    results = asyncio.run(
        download_materi(
            _settings(scele_mode="live", scele_base_url=BASE, scele_timeout_seconds=5),
            "budi.santoso",
            "rahasia",
            [
                DownloadRequest(1, "resource", f"{BASE}/mod/resource/view.php?id=12", "Slide"),
                DownloadRequest(2, "resource", f"{BASE}/mod/resource/view.php?id=11", "Silabus"),
                DownloadRequest(3, "page", f"{BASE}/mod/page/view.php?id=18", "Info"),
                DownloadRequest(4, "url", f"{BASE}/mod/url/view.php?id=13", "Rekaman"),
                DownloadRequest(5, "resource", "https://evil.test/x.pdf", "Asing"),
            ],
            transport=httpx.MockTransport(_download_handler),
        )
    )

    by_key = {r.key: r for r in results}
    assert by_key[1].filename == "Slide 1.pdf" and by_key[1].data == PDF_BYTES
    assert by_key[2].filename == "Silabus.pdf" and by_key[2].mime == "application/pdf"
    assert by_key[3].text == "Info\nAsistensi tiap Jumat."
    assert by_key[4].error and by_key[5].error


def test_import_mock_creates_scele_source_and_links_materi(client: TestClient) -> None:
    _login(client)
    items = client.post("/api/materi/sync-scele", json={}).json()["items"]
    target = next(i for i in items if i["module"] == "resource")
    link = next(i for i in items if i["module"] == "url")

    response = client.post("/api/materi/import", json={"ids": [target["id"], link["id"]]})

    assert response.status_code == 200
    body = response.json()
    assert [i["id"] for i in body["imported"]] == [target["id"]]
    assert [f["id"] for f in body["failed"]] == [link["id"]]
    source_id = body["imported"][0]["sourceId"]
    assert source_id

    source = client.get(f"/api/sources/{source_id}").json()
    assert source["origin"] == "scele"
    assert source["title"] == target["title"]

    # Simpan ulang tidak membuat source dobel.
    again = client.post("/api/materi/import", json={"ids": [target["id"]]}).json()
    assert again["imported"][0]["sourceId"] == source_id

    # Source dihapus → materi bisa disimpan lagi.
    assert client.delete(f"/api/sources/{source_id}").status_code == 200
    listed = {i["id"]: i for i in client.get("/api/materi").json()["items"]}
    assert listed[target["id"]]["sourceId"] is None


def test_import_live_attaches_file_to_matching_matkul(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _login(client)
    items = client.post("/api/materi/sync-scele", json={}).json()["items"]
    target = next(i for i in items if i["matkul"] == "KALKULUS 1" and i["module"] == "resource")
    app.dependency_overrides[get_settings] = lambda: _settings(scele_mode="live")

    async def fake(settings, username, password, requests, **kwargs):
        assert password == "rahasia"
        return [
            Download(key=r.key, filename="Limit.pdf", mime="application/pdf", data=PDF_BYTES)
            for r in requests
        ]

    monkeypatch.setattr(materi_router, "download_materi", fake)

    missing = client.post("/api/materi/import", json={"ids": [target["id"]]})
    assert missing.status_code == 422

    body = client.post(
        "/api/materi/import",
        json={"ids": [target["id"]], "password": "rahasia"},
    ).json()
    source = client.get(f"/api/sources/{body['imported'][0]['sourceId']}").json()
    assert source["type"] == "PDF"
    assert source["file"]["name"] == "Limit.pdf"
    # Matkul SCELE "KALKULUS 1" masuk ke matkul bawaan yang sama.
    assert source["matkul"]["code"] == "kalkulus1"


def test_import_failure_leaves_no_empty_source(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _login(client)
    items = client.post("/api/materi/sync-scele", json={}).json()["items"]
    target = next(i for i in items if i["module"] == "resource")
    app.dependency_overrides[get_settings] = lambda: _settings(scele_mode="live")

    async def empty(settings, username, password, requests, **kwargs):
        return [Download(key=r.key, filename="kosong.pdf", mime="application/pdf", data=b"") for r in requests]

    monkeypatch.setattr(materi_router, "download_materi", empty)
    before = len(client.get("/api/sources").json()["sources"])

    body = client.post(
        "/api/materi/import", json={"ids": [target["id"]], "password": "x"}
    ).json()

    assert body["imported"] == [] and len(body["failed"]) == 1
    assert len(client.get("/api/sources").json()["sources"]) == before


def test_scele_links_crud_and_scope(client: TestClient) -> None:
    assert client.get("/api/materi/links").status_code == 401
    _login(client)
    assert client.get("/api/materi/links").json() == {
        "ok": True,
        "links": [],
        "suggestions": [],
    }

    created = client.post(
        "/api/materi/links",
        json={"matkul": "  Kalkulus   1 ", "url": "https://scele.cs.ui.ac.id/course/view.php?id=5"},
    )
    assert created.status_code == 201
    link = created.json()["link"]
    assert link["matkul"] == "Kalkulus 1"

    duplicate = client.post(
        "/api/materi/links",
        json={"matkul": "kalkulus 1", "url": "https://scele.cs.ui.ac.id/course/view.php?id=6"},
    )
    assert duplicate.status_code == 409

    for bad in ("javascript:alert(1)", "scele.cs.ui.ac.id", "ftp://x.test/a"):
        response = client.post("/api/materi/links", json={"matkul": "PSD", "url": bad})
        assert response.status_code == 422, bad

    edited = client.put(
        f"/api/materi/links/{link['id']}",
        json={"matkul": "Kalkulus 1", "url": "https://scele.cs.ui.ac.id/course/view.php?id=9"},
    )
    assert edited.status_code == 200
    assert edited.json()["link"]["url"].endswith("id=9")

    # Akun lain tidak melihat atau mengubah link ini.
    client.post("/api/auth/logout")
    _login(client, "siti.aminah")
    assert client.get("/api/materi/links").json()["links"] == []
    assert (
        client.put(
            f"/api/materi/links/{link['id']}",
            json={"matkul": "X", "url": "https://x.test"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/materi/links/{link['id']}").status_code == 404

    client.post("/api/auth/logout")
    _login(client)
    assert client.delete(f"/api/materi/links/{link['id']}").status_code == 200
    assert client.get("/api/materi/links").json()["links"] == []


def test_scele_links_suggest_synced_courses(client: TestClient) -> None:
    _login(client)
    items = client.post("/api/materi/sync-scele", json={}).json()["items"]
    courses = {item["matkul"]: item["courseId"] for item in items}

    listed = client.get("/api/materi/links").json()
    suggested = {s["matkul"]: s["url"] for s in listed["suggestions"]}
    assert set(suggested) == set(courses)
    name, course_id = next(iter(courses.items()))
    assert suggested[name].endswith(f"/course/view.php?id={course_id}")

    client.post("/api/materi/links", json={"matkul": name, "url": suggested[name]})
    after = client.get("/api/materi/links").json()
    assert [link["matkul"] for link in after["links"]] == [name]
    assert name not in {s["matkul"] for s in after["suggestions"]}
