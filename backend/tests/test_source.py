from __future__ import annotations

import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend.config import Settings, get_settings
from backend.db import get_engine
from backend.main import app
from backend.models.catatan import (
    CatatanAttachment,
    CatatanMatkul,
    CatatanNote,
    CatatanPertemuan,
    CatatanSticky,
)
from backend.models.source import SourceChat, SourceGymSet, SourceItem
from backend.services.source import MAX_SOURCE_BYTES


def _settings() -> Settings:
    return Settings(
        auth_mode="mock",
        environment="development",
        session_secret="x" * 48,
        public_app_url="http://localhost:3000",
    )


def _login(client: TestClient, username: str) -> None:
    client.post("/api/auth/logout")
    response = client.post(
        "/api/auth/mock/login",
        json={"username": username, "password": "apa-saja"},
    )
    assert response.status_code == 200


@pytest.fixture()
def client():
    app.dependency_overrides[get_settings] = lambda: _settings()
    try:
        with TestClient(app) as test_client:
            with get_engine().begin() as connection:
                for model in (
                    SourceChat,
                    SourceGymSet,
                    SourceItem,
                    CatatanAttachment,
                    CatatanNote,
                    CatatanSticky,
                    CatatanPertemuan,
                    CatatanMatkul,
                ):
                    connection.execute(delete(model))
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _pdf_bytes(text: str) -> bytes:
    """PDF satu halaman berisi teks (cukup untuk diuji ekstraksi)."""

    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )
    return out.getvalue()


def _docx_bytes(paragraphs: list[str]) -> bytes:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = f'<?xml version="1.0"?><w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return out.getvalue()


def _matkul_id(client: TestClient, index: int = 0) -> int:
    return client.get("/api/catatan/matkul").json()["matkul"][index]["id"]


def _create(client: TestClient, **overrides: object) -> dict:
    payload: dict[str, object] = {
        "title": "Rangkuman Integral",
        "matkulId": _matkul_id(client),
        "type": "PDF",
        "access": "PRIVAT",
    }
    payload.update(overrides)
    response = client.post("/api/sources", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


QUESTION = {
    "topic": "Integral",
    "level": "MUDAH",
    "text": "Turunan dari x^2 adalah?",
    "options": ["2x", "x", "x^2", "2"],
    "answer": 0,
    "hint": "Pakai aturan pangkat.",
    "explanation": "d/dx x^n = n x^(n-1).",
}


def test_sources_require_login(client: TestClient) -> None:
    assert client.get("/api/sources").status_code == 401
    assert client.get("/api/sources/gym/sets").status_code == 401
    assert client.post("/api/sources", json={"title": "x", "matkulId": 1}).status_code == 401


def test_new_account_has_no_sources(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    assert client.get("/api/sources").json() == {"sources": []}
    assert client.get("/api/sources/gym/sets").json() == {"sets": []}


def test_create_upload_pdf_extracts_text(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client)
    assert source["matkul"]["code"] == "kalkulus1"
    assert source["file"] is None

    uploaded = client.put(
        f"/api/sources/{source['id']}/file",
        content=_pdf_bytes("Integral tentu adalah luas di bawah kurva"),
        headers={"Content-Type": "application/pdf", "X-File-Name": "materi%20integral.pdf"},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["type"] == "PDF"
    assert body["file"]["name"] == "materi integral.pdf"
    assert "Integral tentu adalah luas" in body["content"]

    listed = client.get("/api/sources").json()["sources"]
    assert [s["id"] for s in listed] == [source["id"]]
    assert listed[0]["content"] == ""  # daftar tidak membawa teks panjang

    downloaded = client.get(f"/api/sources/{source['id']}/file")
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF-")
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert downloaded.headers["content-security-policy"] == "sandbox"


def test_docx_text_and_type_detection(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client, type="PDF")
    body = client.put(
        f"/api/sources/{source['id']}/file",
        content=_docx_bytes(["Bab 1 Rekursi", "Base case wajib ada."]),
        headers={"X-File-Name": "rekursi.docx"},
    ).json()
    assert body["type"] == "DOCX"
    assert body["content"] == "Bab 1 Rekursi\n\nBase case wajib ada."


def test_pasted_content_is_not_overwritten(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client, content="Isi tempelan sendiri")
    body = client.put(
        f"/api/sources/{source['id']}/file",
        content=_pdf_bytes("Teks dari berkas"),
        headers={"X-File-Name": "a.pdf"},
    ).json()
    assert body["content"] == "Isi tempelan sendiri"


def test_upload_limits(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client)
    url = f"/api/sources/{source['id']}/file"
    assert client.put(url, content=b"0" * (MAX_SOURCE_BYTES + 1)).status_code == 413
    assert client.put(url, content=b"").status_code == 422
    # Berkas yang tidak bisa dibaca tetap tersimpan, teksnya kosong.
    broken = client.put(url, content=b"%PDF-rusak", headers={"X-File-Name": "rusak.pdf"})
    assert broken.status_code == 200
    assert broken.json()["content"] == ""


def test_update_and_delete_source(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client)
    psd = _matkul_id(client, 1)

    patched = client.patch(
        f"/api/sources/{source['id']}",
        json={"title": "Judul Baru", "matkulId": psd, "access": "PUBLIK", "content": "isi"},
    ).json()
    assert patched["title"] == "Judul Baru"
    assert patched["matkul"]["code"] == "psd"
    assert patched["access"] == "PUBLIK"
    assert patched["content"] == "isi"

    client.put(f"/api/sources/{source['id']}/gym-set", json={"questions": [QUESTION]})
    assert client.delete(f"/api/sources/{source['id']}").status_code == 200
    assert client.get(f"/api/sources/{source['id']}").status_code == 404
    assert client.get("/api/sources/gym/sets").json() == {"sets": []}


def test_matkul_created_for_source_is_shared_with_catatan(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    matkul = client.post("/api/catatan/matkul", json={"name": "MPK Agama Islam"}).json()
    source = _create(client, matkulId=matkul["id"])
    assert source["matkul"] == {"id": matkul["id"], "code": "mpk-agama-islam", "name": "MPK AGAMA ISLAM"}


def test_gym_set_save_list_get(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client)

    hard = {**QUESTION, "level": "SULIT"}
    saved = client.put(
        f"/api/sources/{source['id']}/gym-set",
        json={"questions": [QUESTION, hard]},
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["slug"] == f"source-{source['id']}"
    assert body["title"] == "Latihan: Rangkuman Integral"
    assert body["level"] == "CAMPURAN"
    assert body["origin"] == "manual"
    assert body["questionCount"] == 2
    assert body["questions"][1]["level"] == "SULIT"

    sets = client.get("/api/sources/gym/sets").json()["sets"]
    assert [s["slug"] for s in sets] == [body["slug"]]
    assert sets[0]["sourceTitle"] == "Rangkuman Integral"
    assert "questions" not in sets[0]

    # Disimpan ulang = ditimpa, bukan set kedua.
    again = client.put(
        f"/api/sources/{source['id']}/gym-set",
        json={"title": "Soal AI", "origin": "ai", "questions": [QUESTION]},
    ).json()
    assert again["questionCount"] == 1
    assert again["level"] == "MUDAH"
    assert len(client.get("/api/sources/gym/sets").json()["sets"]) == 1
    assert client.get(f"/api/sources/{source['id']}").json()["gymSet"]["questionCount"] == 1

    assert client.delete(f"/api/sources/{source['id']}/gym-set").status_code == 200
    assert client.get(f"/api/sources/{source['id']}/gym-set").status_code == 404


def test_gym_set_validation(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client)
    url = f"/api/sources/{source['id']}/gym-set"
    assert client.put(url, json={"questions": []}).status_code == 422
    assert client.put(url, json={"questions": [{**QUESTION, "options": ["a", "b", "c"]}]}).status_code == 422
    assert client.put(url, json={"questions": [{**QUESTION, "answer": 4}]}).status_code == 422
    assert client.put(url, json={"questions": [{**QUESTION, "options": ["a", "", "c", "d"]}]}).status_code == 422


def test_sources_are_isolated(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    source = _create(client, title="Punya Dimas")
    client.put(
        f"/api/sources/{source['id']}/file",
        content=_pdf_bytes("rahasia"),
        headers={"X-File-Name": "a.pdf"},
    )
    client.put(f"/api/sources/{source['id']}/gym-set", json={"questions": [QUESTION]})
    dimas_matkul = source["matkul"]["id"]

    _login(client, "budi.santoso")
    sid = source["id"]
    assert client.get("/api/sources").json() == {"sources": []}
    assert client.get("/api/sources/gym/sets").json() == {"sets": []}
    assert client.get(f"/api/sources/{sid}").status_code == 404
    assert client.patch(f"/api/sources/{sid}", json={"title": "x"}).status_code == 404
    assert client.delete(f"/api/sources/{sid}").status_code == 404
    assert client.get(f"/api/sources/{sid}/file").status_code == 404
    assert client.put(f"/api/sources/{sid}/file", content=b"x").status_code == 404
    assert client.get(f"/api/sources/{sid}/gym-set").status_code == 404
    assert (
        client.put(f"/api/sources/{sid}/gym-set", json={"questions": [QUESTION]}).status_code
        == 404
    )
    assert client.delete(f"/api/sources/{sid}/gym-set").status_code == 404
    # Tidak bisa menaruh source di matkul milik akun lain.
    assert (
        client.post("/api/sources", json={"title": "nyusup", "matkulId": dimas_matkul}).status_code
        == 404
    )

    _login(client, "dimas.pamungkas")
    assert [s["title"] for s in client.get("/api/sources").json()["sources"]] == ["Punya Dimas"]
    assert client.get(f"/api/sources/{sid}/gym-set").json()["questionCount"] == 1


def test_chat_panda_session_is_saved(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    sid = _create(client, content="Integral tentu.")["id"]
    url = f"/api/sources/{sid}/chat"

    # Belum dibaca: 404, dan tidak bisa menyimpan chat tanpa catatan baca.
    assert client.get(url).status_code == 404
    started = client.put(url, json={"messages": [{"role": "user", "content": "halo"}]})
    assert started.status_code == 422
    assert started.json()["detail"]["code"] == "not_started"

    saved = client.put(
        url,
        json={"notes": "Catatan: integral tentu = luas.", "messages": [
            {"role": "assistant", "content": "Panda sudah membaca."}
        ]},
    )
    assert saved.status_code == 200, saved.text
    read_at = saved.json()["readAt"]

    # Kembali ke halaman: sesi masih ada, tidak perlu membaca ulang.
    chat = client.get(url).json()
    assert chat["notes"] == "Catatan: integral tentu = luas."
    assert chat["messages"] == [{"role": "assistant", "content": "Panda sudah membaca."}]

    # Simpan riwayat saja: catatan dan waktu baca tetap.
    history = [
        {"role": "assistant", "content": "Panda sudah membaca."},
        {"role": "user", "content": "Apa itu integral?"},
        {"role": "assistant", "content": "Luas di bawah kurva."},
    ]
    updated = client.put(url, json={"messages": history}).json()
    assert updated["notes"] == "Catatan: integral tentu = luas."
    assert updated["readAt"] == read_at
    assert updated["messages"] == history

    bad = client.put(url, json={"messages": [{"role": "system", "content": "x"}]})
    assert bad.status_code == 422
    too_many = client.put(url, json={"messages": [{"role": "user", "content": "x"}] * 101})
    assert too_many.status_code == 422

    assert client.delete(url).json() == {"ok": True}
    assert client.get(url).status_code == 404


def test_chat_panda_is_isolated_and_deleted_with_source(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    sid = _create(client, content="Rahasia.")["id"]
    url = f"/api/sources/{sid}/chat"
    client.put(url, json={"notes": "catatan dimas", "messages": []})

    _login(client, "budi.santoso")
    assert client.get(url).status_code == 404
    assert client.put(url, json={"notes": "nyusup", "messages": []}).status_code == 404
    assert client.delete(url).status_code == 404

    _login(client, "dimas.pamungkas")
    assert client.get(url).json()["notes"] == "catatan dimas"
    assert client.delete(f"/api/sources/{sid}").status_code == 200
    with get_engine().begin() as connection:
        assert connection.execute(select(SourceChat.id)).first() is None
