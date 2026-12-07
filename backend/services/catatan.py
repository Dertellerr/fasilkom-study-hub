"""Logika bisnis fitur Catatan Kuliah.

Aturan isolasi: setiap fungsi menerima ``username`` dari sesi SSO dan SELALU
memfilter dengan nilai itu. Baris milik akun lain diperlakukan seolah tidak
ada (404), sehingga akun A tidak bisa membaca, mengubah, atau bahkan
memastikan keberadaan data akun B.
"""

from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload, undefer

from backend.models.catatan import (
    CatatanAttachment,
    CatatanMatkul,
    CatatanNote,
    CatatanPertemuan,
    CatatanSticky,
)
from backend.schemas.catatan import (
    NoteCreate,
    NoteUpdate,
    StickyCreate,
    StickyUpdate,
)

# Sama dengan MATKUL di app/data.ts supaya kode bisa dipakai lintas fitur.
DEFAULT_MATKUL: tuple[tuple[str, str], ...] = (
    ("kalkulus1", "KALKULUS 1"),
    ("psd", "PSD"),
    ("ddp1", "DDP 1"),
    ("matdis1", "MATDIS 1"),
    ("aljabar", "ALJABAR LINEAR"),
    ("fisika", "FISIKA DASAR"),
)
DEFAULT_PERTEMUAN = 7

MAX_MATKUL = 30
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_ATTACHMENTS_PER_NOTE = 10
MAX_STICKIES = 50


class CatatanError(Exception):
    """Error yang aman ditampilkan ke pengguna."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _not_found(what: str) -> CatatanError:
    return CatatanError(404, "not_found", f"{what} tidak ditemukan.")


# ---------- Mata kuliah & pertemuan ----------


def ensure_defaults(session: Session, username: str) -> None:
    """Buat matkul & pertemuan bawaan saat akun pertama kali membuka Catatan."""

    exists = session.scalar(
        select(CatatanMatkul.id).where(CatatanMatkul.username == username).limit(1)
    )
    if exists is not None:
        return

    for code, name in DEFAULT_MATKUL:
        matkul = CatatanMatkul(username=username, code=code, name=name)
        matkul.pertemuan = [
            CatatanPertemuan(username=username, number=n)
            for n in range(1, DEFAULT_PERTEMUAN + 1)
        ]
        session.add(matkul)
    try:
        session.commit()
    except IntegrityError:
        # Dua request pertama datang bersamaan: yang lain sudah membuatnya.
        session.rollback()


def list_matkul(session: Session, username: str) -> list[CatatanMatkul]:
    ensure_defaults(session, username)
    return list(
        session.scalars(
            select(CatatanMatkul)
            .where(CatatanMatkul.username == username)
            .options(selectinload(CatatanMatkul.pertemuan))
            .order_by(CatatanMatkul.id)
        ).all()
    )


def _get_matkul(session: Session, username: str, matkul_id: int) -> CatatanMatkul:
    matkul = session.scalar(
        select(CatatanMatkul)
        .where(CatatanMatkul.id == matkul_id, CatatanMatkul.username == username)
        .options(selectinload(CatatanMatkul.pertemuan))
    )
    if matkul is None:
        raise _not_found("Mata kuliah")
    return matkul


def _get_pertemuan(
    session: Session, username: str, pertemuan_id: int
) -> CatatanPertemuan:
    pertemuan = session.scalar(
        select(CatatanPertemuan).where(
            CatatanPertemuan.id == pertemuan_id,
            CatatanPertemuan.username == username,
        )
    )
    if pertemuan is None:
        raise _not_found("Pertemuan")
    return pertemuan


def _slug(name: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return value[:30] or "matkul"


def create_matkul(session: Session, username: str, name: str) -> CatatanMatkul:
    clean = " ".join(name.split()).upper()
    if not clean:
        raise CatatanError(422, "invalid_name", "Nama mata kuliah wajib diisi.")

    owned = list(
        session.scalars(
            select(CatatanMatkul).where(CatatanMatkul.username == username)
        ).all()
    )
    if any(m.name.upper() == clean for m in owned):
        raise CatatanError(409, "duplicate", f"Mata kuliah {clean} sudah ada.")
    if len(owned) >= MAX_MATKUL:
        raise CatatanError(
            422, "limit", f"Maksimal {MAX_MATKUL} mata kuliah per akun."
        )

    codes = {m.code for m in owned}
    base = _slug(clean)
    code, n = base, 2
    while code in codes:
        code = f"{base}-{n}"
        n += 1

    matkul = CatatanMatkul(username=username, code=code, name=clean)
    # Matkul baru langsung punya pertemuan 1 supaya bisa dipakai mencatat.
    matkul.pertemuan = [CatatanPertemuan(username=username, number=1)]
    session.add(matkul)
    session.commit()
    return _get_matkul(session, username, matkul.id)


def create_pertemuan(
    session: Session,
    username: str,
    matkul_id: int,
    *,
    number: int | None,
    title: str | None,
) -> CatatanMatkul:
    matkul = _get_matkul(session, username, matkul_id)
    used = {p.number for p in matkul.pertemuan}
    if number is None:
        number = max(used, default=0) + 1
    if number > 99:
        raise CatatanError(422, "limit", "Nomor pertemuan maksimal 99.")
    if number in used:
        raise CatatanError(409, "duplicate", f"Pertemuan {number} sudah ada.")

    session.add(
        CatatanPertemuan(
            username=username,
            matkul_id=matkul.id,
            number=number,
            title=(title or "").strip() or None,
        )
    )
    session.commit()
    session.expire(matkul)
    return _get_matkul(session, username, matkul_id)


# ---------- Item catatan ----------


def _note_query(username: str):
    return (
        select(CatatanNote)
        .where(CatatanNote.username == username)
        .options(selectinload(CatatanNote.attachments))
    )


def _get_note(session: Session, username: str, note_id: int) -> CatatanNote:
    note = session.scalar(_note_query(username).where(CatatanNote.id == note_id))
    if note is None:
        raise _not_found("Catatan")
    return note


def _check_location(
    session: Session, username: str, matkul_id: int, pertemuan_id: int
) -> None:
    pertemuan = _get_pertemuan(session, username, pertemuan_id)
    if pertemuan.matkul_id != matkul_id:
        raise CatatanError(
            422, "invalid_location", "Pertemuan itu bukan milik mata kuliah ini."
        )


def list_notes(
    session: Session, username: str, pertemuan_id: int
) -> list[CatatanNote]:
    _get_pertemuan(session, username, pertemuan_id)
    return list(
        session.scalars(
            _note_query(username)
            .where(CatatanNote.pertemuan_id == pertemuan_id)
            .order_by(CatatanNote.created_at, CatatanNote.id)
        ).all()
    )


def create_note(session: Session, username: str, payload: NoteCreate) -> CatatanNote:
    _check_location(session, username, payload.matkul_id, payload.pertemuan_id)
    if not payload.title and not payload.body:
        raise CatatanError(422, "empty", "Catatan masih kosong.")

    note = CatatanNote(
        username=username,
        matkul_id=payload.matkul_id,
        pertemuan_id=payload.pertemuan_id,
        kind=payload.kind,
        title=payload.title,
        body=payload.body,
    )
    session.add(note)
    session.commit()
    return _get_note(session, username, note.id)


def update_note(
    session: Session, username: str, note_id: int, payload: NoteUpdate
) -> CatatanNote:
    note = _get_note(session, username, note_id)
    changes = payload.model_dump(exclude_unset=True)

    matkul_id = changes.get("matkul_id") or note.matkul_id
    pertemuan_id = changes.get("pertemuan_id") or note.pertemuan_id
    if matkul_id != note.matkul_id or pertemuan_id != note.pertemuan_id:
        _check_location(session, username, matkul_id, pertemuan_id)
        note.matkul_id = matkul_id
        note.pertemuan_id = pertemuan_id

    for field in ("kind", "title", "body"):
        if changes.get(field) is not None:
            setattr(note, field, changes[field])

    session.commit()
    session.expire(note)
    return _get_note(session, username, note_id)


def delete_note(session: Session, username: str, note_id: int) -> None:
    note = _get_note(session, username, note_id)
    session.delete(note)  # lampiran ikut terhapus (cascade)
    session.commit()


# ---------- Lampiran ----------


def add_attachment(
    session: Session,
    username: str,
    note_id: int,
    *,
    kind: str,
    filename: str,
    mime: str,
    data: bytes,
    duration_seconds: int | None,
) -> CatatanAttachment:
    note = _get_note(session, username, note_id)
    if not data:
        raise CatatanError(422, "empty_file", "Berkas kosong.")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise CatatanError(413, "too_large", "Ukuran lampiran maksimal 10 MB.")
    if len(note.attachments) >= MAX_ATTACHMENTS_PER_NOTE:
        raise CatatanError(
            422, "limit", f"Maksimal {MAX_ATTACHMENTS_PER_NOTE} lampiran per catatan."
        )

    attachment = CatatanAttachment(
        username=username,
        note_id=note.id,
        kind=kind,
        filename=filename,
        mime=mime,
        size=len(data),
        duration_seconds=duration_seconds if kind == "audio" else None,
        data=data,
    )
    session.add(attachment)
    session.commit()
    return attachment


def get_attachment(
    session: Session, username: str, attachment_id: int, *, with_data: bool = False
) -> CatatanAttachment:
    query = select(CatatanAttachment).where(
        CatatanAttachment.id == attachment_id,
        CatatanAttachment.username == username,
    )
    if with_data:
        query = query.options(undefer(CatatanAttachment.data))
    attachment = session.scalar(query)
    if attachment is None:
        raise _not_found("Lampiran")
    return attachment


def delete_attachment(session: Session, username: str, attachment_id: int) -> None:
    session.delete(get_attachment(session, username, attachment_id))
    session.commit()


# ---------- Sticky note ----------


def list_stickies(session: Session, username: str) -> list[CatatanSticky]:
    return list(
        session.scalars(
            select(CatatanSticky)
            .where(CatatanSticky.username == username)
            .order_by(CatatanSticky.created_at.desc(), CatatanSticky.id.desc())
        ).all()
    )


def _get_sticky(session: Session, username: str, sticky_id: int) -> CatatanSticky:
    sticky = session.scalar(
        select(CatatanSticky).where(
            CatatanSticky.id == sticky_id, CatatanSticky.username == username
        )
    )
    if sticky is None:
        raise _not_found("Sticky note")
    return sticky


def create_sticky(
    session: Session, username: str, payload: StickyCreate
) -> CatatanSticky:
    count = session.scalar(
        select(func.count(CatatanSticky.id)).where(CatatanSticky.username == username)
    )
    if (count or 0) >= MAX_STICKIES:
        raise CatatanError(422, "limit", f"Maksimal {MAX_STICKIES} sticky note.")

    sticky = CatatanSticky(username=username, text=payload.text, color=payload.color)
    session.add(sticky)
    session.commit()
    return sticky


def update_sticky(
    session: Session, username: str, sticky_id: int, payload: StickyUpdate
) -> CatatanSticky:
    sticky = _get_sticky(session, username, sticky_id)
    if payload.text is not None:
        sticky.text = payload.text
    if payload.color is not None:
        sticky.color = payload.color
    session.commit()
    return sticky


def delete_sticky(session: Session, username: str, sticky_id: int) -> None:
    session.delete(_get_sticky(session, username, sticky_id))
    session.commit()
