"""Endpoint REST untuk fitur Catatan Kuliah.

Semua endpoint wajib login (cookie sesi SSO) dan hanya menyentuh data milik
akun yang sedang login.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TypeVar
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from backend.db import get_session
from backend.dependencies import get_current_user
from backend.models.user import UserProfile
from backend.schemas.catatan import (
    AttachmentKind,
    AttachmentOut,
    MatkulCreate,
    MatkulList,
    MatkulOut,
    NoteCreate,
    NoteList,
    NoteOut,
    NoteUpdate,
    OkResult,
    PertemuanCreate,
    StickyCreate,
    StickyList,
    StickyOut,
    StickyUpdate,
)
from backend.services import catatan as svc

router = APIRouter()

T = TypeVar("T")

_SAFE_MIME = re.compile(r"^[a-z0-9][a-z0-9.+-]*/[a-z0-9][a-z0-9.+-]*$")


def _run(action: Callable[[], T]) -> T:
    """Ubah CatatanError dari service menjadi respons HTTP yang rapi."""

    try:
        return action()
    except svc.CatatanError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


def _clean_filename(raw: str) -> str:
    name = unquote(raw or "").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:200] or "lampiran"


def _clean_mime(raw: str | None) -> str:
    base = (raw or "").split(";")[0].strip().lower()
    return base if _SAFE_MIME.match(base) else "application/octet-stream"


# ---------- Mata kuliah & pertemuan ----------


@router.get("/matkul", response_model=MatkulList)
def get_matkul(
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> MatkulList:
    """Mata kuliah + pertemuan milik akun (default dibuat saat pertama kali)."""

    items = svc.list_matkul(session, user.username)
    return MatkulList(matkul=[MatkulOut.from_model(m) for m in items])


@router.post("/matkul", response_model=MatkulOut, status_code=status.HTTP_201_CREATED)
def post_matkul(
    payload: MatkulCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> MatkulOut:
    matkul = _run(lambda: svc.create_matkul(session, user.username, payload.name))
    return MatkulOut.from_model(matkul)


@router.post(
    "/matkul/{matkul_id}/pertemuan",
    response_model=MatkulOut,
    status_code=status.HTTP_201_CREATED,
)
def post_pertemuan(
    matkul_id: int,
    payload: PertemuanCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> MatkulOut:
    matkul = _run(
        lambda: svc.create_pertemuan(
            session,
            user.username,
            matkul_id,
            number=payload.number,
            title=payload.title,
        )
    )
    return MatkulOut.from_model(matkul)


# ---------- Item catatan ----------


@router.get("/notes", response_model=NoteList)
def get_notes(
    pertemuan_id: int = Query(alias="pertemuanId", ge=1),
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> NoteList:
    notes = _run(lambda: svc.list_notes(session, user.username, pertemuan_id))
    return NoteList(notes=[NoteOut.from_model(n) for n in notes])


@router.post("/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def post_note(
    payload: NoteCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> NoteOut:
    note = _run(lambda: svc.create_note(session, user.username, payload))
    return NoteOut.from_model(note)


@router.patch("/notes/{note_id}", response_model=NoteOut)
def patch_note(
    note_id: int,
    payload: NoteUpdate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> NoteOut:
    note = _run(lambda: svc.update_note(session, user.username, note_id, payload))
    return NoteOut.from_model(note)


@router.delete("/notes/{note_id}", response_model=OkResult)
def remove_note(
    note_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> OkResult:
    _run(lambda: svc.delete_note(session, user.username, note_id))
    return OkResult()


# ---------- Lampiran (berkas & rekaman suara) ----------


@router.post(
    "/notes/{note_id}/attachments",
    response_model=AttachmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_attachment(
    note_id: int,
    request: Request,
    kind: AttachmentKind = Query(default="file"),
    duration: int | None = Query(default=None, ge=0, le=36_000),
    x_file_name: str = Header(default="lampiran"),
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> AttachmentOut:
    """Isi berkas dikirim sebagai body mentah; nama berkas di header X-File-Name."""

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > svc.MAX_ATTACHMENT_BYTES:
        raise HTTPException(
            status_code=413,
            detail={"code": "too_large", "message": "Ukuran lampiran maksimal 10 MB."},
        )

    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > svc.MAX_ATTACHMENT_BYTES:
            raise HTTPException(
                status_code=413,
                detail={"code": "too_large", "message": "Ukuran lampiran maksimal 10 MB."},
            )
        chunks.append(chunk)

    attachment = _run(
        lambda: svc.add_attachment(
            session,
            user.username,
            note_id,
            kind=kind,
            filename=_clean_filename(x_file_name),
            mime=_clean_mime(request.headers.get("content-type")),
            data=b"".join(chunks),
            duration_seconds=duration,
        )
    )
    return AttachmentOut(
        id=attachment.id,
        kind=attachment.kind,
        filename=attachment.filename,
        mime=attachment.mime,
        size=attachment.size,
        duration_seconds=attachment.duration_seconds,
    )


@router.get("/attachments/{attachment_id}")
def download_attachment(
    attachment_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    attachment = _run(
        lambda: svc.get_attachment(session, user.username, attachment_id, with_data=True)
    )
    return Response(
        content=attachment.data,
        media_type=attachment.mime,
        headers={
            # Selalu sebagai unduhan + sandbox: berkas HTML/SVG yang diunggah
            # tidak bisa berjalan sebagai halaman di domain aplikasi.
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(attachment.filename)}"
            ),
            "Content-Security-Policy": "sandbox",
        },
    )


@router.delete("/attachments/{attachment_id}", response_model=OkResult)
def remove_attachment(
    attachment_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> OkResult:
    _run(lambda: svc.delete_attachment(session, user.username, attachment_id))
    return OkResult()


# ---------- Sticky note ----------


@router.get("/stickies", response_model=StickyList)
def get_stickies(
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> StickyList:
    items = svc.list_stickies(session, user.username)
    return StickyList(stickies=[StickyOut.from_model(s) for s in items])


@router.post("/stickies", response_model=StickyOut, status_code=status.HTTP_201_CREATED)
def post_sticky(
    payload: StickyCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> StickyOut:
    sticky = _run(lambda: svc.create_sticky(session, user.username, payload))
    return StickyOut.from_model(sticky)


@router.patch("/stickies/{sticky_id}", response_model=StickyOut)
def patch_sticky(
    sticky_id: int,
    payload: StickyUpdate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> StickyOut:
    sticky = _run(lambda: svc.update_sticky(session, user.username, sticky_id, payload))
    return StickyOut.from_model(sticky)


@router.delete("/stickies/{sticky_id}", response_model=OkResult)
def remove_sticky(
    sticky_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> OkResult:
    _run(lambda: svc.delete_sticky(session, user.username, sticky_id))
    return OkResult()
