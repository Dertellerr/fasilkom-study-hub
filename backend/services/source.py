"""Logika bisnis Source Terdahulu dan set soal Gym dari source.

Aturan isolasi sama dengan Catatan Kuliah: setiap fungsi menerima
``username`` dari sesi SSO dan selalu memfilter dengan nilai itu. Source,
berkas, dan soal milik akun lain diperlakukan seolah tidak ada (404).
"""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session, defer, selectinload, undefer

from backend.models.catatan import CatatanMatkul
from backend.models.source import SourceChat, SourceGymSet, SourceItem, utcnow
from backend.schemas.source import (
    GymSetSave,
    SourceChatSave,
    SourceCreate,
    SourceUpdate,
)
from backend.services.catatan import CatatanError, ensure_defaults
from backend.services.extract import extract_text, type_from_filename

MAX_SOURCES = 200
MAX_SOURCE_BYTES = 25 * 1024 * 1024

SourceError = CatatanError


def _not_found(what: str) -> SourceError:
    return SourceError(404, "not_found", f"{what} tidak ditemukan.")


def _owned_matkul(session: Session, username: str, matkul_id: int) -> CatatanMatkul:
    ensure_defaults(session, username)
    matkul = session.scalar(
        select(CatatanMatkul).where(
            CatatanMatkul.id == matkul_id, CatatanMatkul.username == username
        )
    )
    if matkul is None:
        raise _not_found("Mata kuliah")
    return matkul


def _source_query(username: str):
    return (
        select(SourceItem)
        .where(SourceItem.username == username)
        .options(selectinload(SourceItem.matkul), selectinload(SourceItem.gym_set))
    )


# ---------- Source ----------


def list_sources(session: Session, username: str) -> list[SourceItem]:
    return list(
        session.scalars(
            _source_query(username)
            # Daftar tidak butuh teks materi yang bisa panjang.
            .options(defer(SourceItem.content))
            .order_by(SourceItem.created_at.desc(), SourceItem.id.desc())
        ).all()
    )


def get_source(session: Session, username: str, source_id: int) -> SourceItem:
    item = session.scalar(_source_query(username).where(SourceItem.id == source_id))
    if item is None:
        raise _not_found("Source")
    return item


def create_source(session: Session, username: str, payload: SourceCreate) -> SourceItem:
    matkul = _owned_matkul(session, username, payload.matkul_id)
    count = len(
        session.scalars(
            select(SourceItem.id).where(SourceItem.username == username)
        ).all()
    )
    if count >= MAX_SOURCES:
        raise SourceError(422, "limit", f"Maksimal {MAX_SOURCES} source per akun.")

    item = SourceItem(
        username=username,
        matkul_id=matkul.id,
        title=payload.title,
        type=payload.type,
        access=payload.access,
        content=payload.content.strip(),
    )
    session.add(item)
    session.commit()
    return get_source(session, username, item.id)


def update_source(
    session: Session, username: str, source_id: int, payload: SourceUpdate
) -> SourceItem:
    item = get_source(session, username, source_id)
    if payload.matkul_id is not None and payload.matkul_id != item.matkul_id:
        item.matkul_id = _owned_matkul(session, username, payload.matkul_id).id
    if payload.title is not None:
        title = " ".join(payload.title.split())
        if not title:
            raise SourceError(422, "invalid_title", "Judul wajib diisi.")
        item.title = title
    if payload.access is not None:
        item.access = payload.access
    if payload.content is not None:
        item.content = payload.content.strip()
    session.commit()
    session.expire(item)
    return get_source(session, username, source_id)


def delete_source(session: Session, username: str, source_id: int) -> None:
    item = get_source(session, username, source_id)
    session.delete(item)  # set soal Gym dan sesi Chat Panda ikut terhapus (cascade)
    session.commit()


def attach_file(
    session: Session,
    username: str,
    source_id: int,
    *,
    filename: str,
    mime: str,
    data: bytes,
) -> SourceItem:
    """Simpan berkas asli, lalu isi teks materi bila masih kosong."""

    item = get_source(session, username, source_id)
    if not data:
        raise SourceError(422, "empty_file", "Berkas kosong.")
    if len(data) > MAX_SOURCE_BYTES:
        raise SourceError(413, "too_large", "Ukuran berkas maksimal 25 MB.")

    item.file_name = filename
    item.file_mime = mime
    item.file_size = len(data)
    item.file_data = data
    detected = type_from_filename(filename)
    if detected:
        item.type = detected
    if not item.content.strip():
        item.content = extract_text(filename, data)
    session.commit()
    session.expire(item)
    return get_source(session, username, source_id)


def get_file(session: Session, username: str, source_id: int) -> SourceItem:
    item = session.scalar(
        select(SourceItem)
        .where(SourceItem.id == source_id, SourceItem.username == username)
        .options(undefer(SourceItem.file_data))
    )
    if item is None or not item.file_name or item.file_data is None:
        raise _not_found("Berkas source")
    return item


# ---------- Set soal Gym ----------


def _set_query(username: str):
    return (
        select(SourceGymSet)
        .where(SourceGymSet.username == username)
        .options(
            selectinload(SourceGymSet.source).selectinload(SourceItem.matkul),
        )
    )


def list_gym_sets(session: Session, username: str) -> list[SourceGymSet]:
    return list(
        session.scalars(
            _set_query(username).order_by(
                SourceGymSet.updated_at.desc(), SourceGymSet.id.desc()
            )
        ).all()
    )


def get_gym_set(session: Session, username: str, source_id: int) -> SourceGymSet:
    gym_set = session.scalar(
        _set_query(username).where(SourceGymSet.source_id == source_id)
    )
    if gym_set is None:
        raise _not_found("Set soal")
    return gym_set


def save_gym_set(
    session: Session, username: str, source_id: int, payload: GymSetSave
) -> SourceGymSet:
    item = get_source(session, username, source_id)
    questions = [q.model_dump() for q in payload.questions]
    title = (payload.title or "").strip() or f"Latihan: {item.title}"

    gym_set = item.gym_set
    if gym_set is None:
        gym_set = SourceGymSet(username=username, source_id=item.id)
        session.add(gym_set)
    gym_set.title = title[:200]
    gym_set.level = payload.level or "CAMPURAN"
    gym_set.origin = payload.origin
    gym_set.questions_json = json.dumps(questions, ensure_ascii=False)
    gym_set.question_count = len(questions)
    session.commit()
    session.expire_all()
    return get_gym_set(session, username, source_id)


def delete_gym_set(session: Session, username: str, source_id: int) -> None:
    session.delete(get_gym_set(session, username, source_id))
    session.commit()


# ---------- Sesi Chat Panda ----------


def get_chat(session: Session, username: str, source_id: int) -> SourceChat:
    get_source(session, username, source_id)
    chat = session.scalar(
        select(SourceChat).where(
            SourceChat.source_id == source_id, SourceChat.username == username
        )
    )
    if chat is None:
        raise _not_found("Sesi Chat Panda")
    return chat


def save_chat(
    session: Session, username: str, source_id: int, payload: SourceChatSave
) -> SourceChat:
    """Buat sesi (wajib ``notes``) atau perbarui riwayat chat. ``notes`` baru
    berarti materi dibaca ulang, jadi ``read_at`` ikut diperbarui."""

    item = get_source(session, username, source_id)
    chat = session.scalar(select(SourceChat).where(SourceChat.source_id == item.id))
    if chat is None:
        if payload.notes is None:
            raise SourceError(
                422,
                "not_started",
                "Tekan MULAI CHAT PANDA dulu supaya Panda membaca materinya.",
            )
        chat = SourceChat(username=username, source_id=item.id)
        session.add(chat)
    if payload.notes is not None:
        chat.notes = payload.notes.strip()
        chat.read_at = utcnow()
    chat.messages_json = json.dumps(
        [m.model_dump() for m in payload.messages], ensure_ascii=False
    )
    session.commit()
    session.expire_all()
    return get_chat(session, username, source_id)


def delete_chat(session: Session, username: str, source_id: int) -> None:
    session.delete(get_chat(session, username, source_id))
    session.commit()
