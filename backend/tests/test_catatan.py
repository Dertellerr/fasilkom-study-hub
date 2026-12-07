from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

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
from backend.services.catatan import MAX_ATTACHMENT_BYTES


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


def _first_location(client: TestClient) -> tuple[int, int]:
    matkul = client.get("/api/catatan/matkul").json()["matkul"][0]
    return matkul["id"], matkul["pertemuan"][0]["id"]


def _create_note(client: TestClient, **overrides: object) -> dict:
    matkul_id, pertemuan_id = _first_location(client)
    payload: dict[str, object] = {
        "matkulId": matkul_id,
        "pertemuanId": pertemuan_id,
        "kind": "consider",
        "title": "Limit",
        "body": "Ingat aturan L'Hospital",
    }
    payload.update(overrides)
    response = client.post("/api/catatan/notes", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_catatan_requires_login(client: TestClient) -> None:
    assert client.get("/api/catatan/matkul").status_code == 401
    assert client.get("/api/catatan/notes?pertemuanId=1").status_code == 401
    assert client.get("/api/catatan/stickies").status_code == 401
    assert (
        client.post(
            "/api/catatan/notes",
            json={"matkulId": 1, "pertemuanId": 1, "kind": "loss", "title": "x"},
        ).status_code
        == 401
    )


def test_new_account_gets_default_matkul(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")

    matkul = client.get("/api/catatan/matkul").json()["matkul"]

    assert [m["code"] for m in matkul] == [
        "kalkulus1",
        "psd",
        "ddp1",
        "matdis1",
        "aljabar",
        "fisika",
    ]
    assert [p["number"] for p in matkul[0]["pertemuan"]] == list(range(1, 8))
    # Dipanggil lagi tidak menggandakan data bawaan.
    assert len(client.get("/api/catatan/matkul").json()["matkul"]) == 6


def test_note_crud(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    note = _create_note(client)
    assert note["kind"] == "consider"
    assert note["attachments"] == []

    listed = client.get(
        f"/api/catatan/notes?pertemuanId={note['pertemuanId']}"
    ).json()["notes"]
    assert [n["id"] for n in listed] == [note["id"]]

    patched = client.patch(
        f"/api/catatan/notes/{note['id']}",
        json={"kind": "question", "body": "Kenapa 0/0?"},
    )
    assert patched.status_code == 200
    assert patched.json()["kind"] == "question"
    assert patched.json()["title"] == "Limit"
    assert patched.json()["body"] == "Kenapa 0/0?"

    assert client.delete(f"/api/catatan/notes/{note['id']}").status_code == 200
    assert (
        client.get(f"/api/catatan/notes?pertemuanId={note['pertemuanId']}").json()[
            "notes"
        ]
        == []
    )


def test_note_validation(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    matkul = client.get("/api/catatan/matkul").json()["matkul"]
    other_pertemuan = matkul[1]["pertemuan"][0]["id"]

    empty = client.post(
        "/api/catatan/notes",
        json={
            "matkulId": matkul[0]["id"],
            "pertemuanId": matkul[0]["pertemuan"][0]["id"],
            "kind": "paham",
        },
    )
    assert empty.status_code == 422

    mismatch = client.post(
        "/api/catatan/notes",
        json={
            "matkulId": matkul[0]["id"],
            "pertemuanId": other_pertemuan,
            "kind": "paham",
            "title": "x",
        },
    )
    assert mismatch.status_code == 422

    bad_kind = client.post(
        "/api/catatan/notes",
        json={
            "matkulId": matkul[0]["id"],
            "pertemuanId": matkul[0]["pertemuan"][0]["id"],
            "kind": "lainnya",
            "title": "x",
        },
    )
    assert bad_kind.status_code == 422


def test_create_matkul_and_pertemuan(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")

    created = client.post("/api/catatan/matkul", json={"name": "  struktur data "})
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "STRUKTUR DATA"
    assert body["code"] == "struktur-data"
    assert [p["number"] for p in body["pertemuan"]] == [1]

    duplicate = client.post("/api/catatan/matkul", json={"name": "Struktur Data"})
    assert duplicate.status_code == 409

    added = client.post(f"/api/catatan/matkul/{body['id']}/pertemuan", json={})
    assert added.status_code == 201
    assert [p["number"] for p in added.json()["pertemuan"]] == [1, 2]

    again = client.post(
        f"/api/catatan/matkul/{body['id']}/pertemuan", json={"number": 2}
    )
    assert again.status_code == 409

    names = [m["name"] for m in client.get("/api/catatan/matkul").json()["matkul"]]
    assert "STRUKTUR DATA" in names


def test_accounts_are_isolated(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    note = _create_note(client, kind="loss", title="Rahasia Dimas")
    attachment = client.post(
        f"/api/catatan/notes/{note['id']}/attachments?kind=file",
        content=b"isi berkas",
        headers={"Content-Type": "text/plain", "X-File-Name": "rahasia.txt"},
    ).json()
    sticky = client.post("/api/catatan/stickies", json={"text": "punya dimas"}).json()
    client.post("/api/catatan/matkul", json={"name": "Matkul Dimas"})

    _login(client, "budi.santoso")

    # B punya matkul bawaannya sendiri dan tidak melihat matkul buatan A.
    names = [m["name"] for m in client.get("/api/catatan/matkul").json()["matkul"]]
    assert "MATKUL DIMAS" not in names
    assert len(names) == 6

    # Baca, ubah, hapus milik A -> 404 (seolah tidak ada).
    assert (
        client.get(f"/api/catatan/notes?pertemuanId={note['pertemuanId']}").status_code
        == 404
    )
    assert (
        client.patch(f"/api/catatan/notes/{note['id']}", json={"title": "x"}).status_code
        == 404
    )
    assert client.delete(f"/api/catatan/notes/{note['id']}").status_code == 404
    assert client.get(f"/api/catatan/attachments/{attachment['id']}").status_code == 404
    assert (
        client.delete(f"/api/catatan/attachments/{attachment['id']}").status_code == 404
    )
    assert (
        client.post(
            f"/api/catatan/notes/{note['id']}/attachments",
            content=b"x",
            headers={"X-File-Name": "a.txt"},
        ).status_code
        == 404
    )
    assert client.get("/api/catatan/stickies").json()["stickies"] == []
    assert client.delete(f"/api/catatan/stickies/{sticky['id']}").status_code == 404

    # B tidak bisa menaruh catatan di pertemuan milik A.
    assert (
        client.post(
            "/api/catatan/notes",
            json={
                "matkulId": note["matkulId"],
                "pertemuanId": note["pertemuanId"],
                "kind": "consider",
                "title": "nyusup",
            },
        ).status_code
        == 404
    )

    # Data A tetap utuh setelah login ulang.
    _login(client, "dimas.pamungkas")
    notes = client.get(
        f"/api/catatan/notes?pertemuanId={note['pertemuanId']}"
    ).json()["notes"]
    assert [n["title"] for n in notes] == ["Rahasia Dimas"]
    assert len(notes[0]["attachments"]) == 1
    assert [s["text"] for s in client.get("/api/catatan/stickies").json()["stickies"]] == [
        "punya dimas"
    ]


def test_attachment_upload_download_delete(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    note = _create_note(client)

    uploaded = client.post(
        f"/api/catatan/notes/{note['id']}/attachments?kind=audio&duration=42",
        content=b"\x1a\x45\xdf\xa3audio",
        headers={
            "Content-Type": "audio/webm;codecs=opus",
            "X-File-Name": "rekaman%20kuliah.webm",
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    info = uploaded.json()
    assert info["kind"] == "audio"
    assert info["filename"] == "rekaman kuliah.webm"
    assert info["mime"] == "audio/webm"
    assert info["durationSeconds"] == 42
    assert info["size"] == 9

    downloaded = client.get(f"/api/catatan/attachments/{info['id']}")
    assert downloaded.status_code == 200
    assert downloaded.content == b"\x1a\x45\xdf\xa3audio"
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert downloaded.headers["content-security-policy"] == "sandbox"
    assert downloaded.headers["cache-control"] == "no-store"

    listed = client.get(
        f"/api/catatan/notes?pertemuanId={note['pertemuanId']}"
    ).json()["notes"]
    assert listed[0]["attachments"][0]["id"] == info["id"]

    assert client.delete(f"/api/catatan/attachments/{info['id']}").status_code == 200
    assert client.get(f"/api/catatan/attachments/{info['id']}").status_code == 404


def test_attachment_limits(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    note = _create_note(client)
    url = f"/api/catatan/notes/{note['id']}/attachments"

    too_big = client.post(url, content=b"0" * (MAX_ATTACHMENT_BYTES + 1))
    assert too_big.status_code == 413

    empty = client.post(url, content=b"")
    assert empty.status_code == 422

    weird = client.post(
        url,
        content=b"abc",
        headers={"Content-Type": "text/html<script>", "X-File-Name": "../../etc/passwd"},
    )
    assert weird.status_code == 201
    assert weird.json()["mime"] == "application/octet-stream"
    assert weird.json()["filename"] == "passwd"


def test_deleting_note_removes_attachments(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")
    note = _create_note(client)
    info = client.post(
        f"/api/catatan/notes/{note['id']}/attachments", content=b"x"
    ).json()

    client.delete(f"/api/catatan/notes/{note['id']}")

    assert client.get(f"/api/catatan/attachments/{info['id']}").status_code == 404


def test_stickies_crud(client: TestClient) -> None:
    _login(client, "dimas.pamungkas")

    created = client.post(
        "/api/catatan/stickies", json={"text": "UTS kalkulus", "color": "#FFC099"}
    )
    assert created.status_code == 201
    sticky = created.json()
    assert sticky["color"] == "#ffc099"

    bad = client.post("/api/catatan/stickies", json={"text": "x", "color": "red"})
    assert bad.status_code == 422

    patched = client.patch(
        f"/api/catatan/stickies/{sticky['id']}", json={"text": "UTS kalkulus senin"}
    )
    assert patched.json()["text"] == "UTS kalkulus senin"

    assert client.delete(f"/api/catatan/stickies/{sticky['id']}").status_code == 200
    assert client.get("/api/catatan/stickies").json()["stickies"] == []
