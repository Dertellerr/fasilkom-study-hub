"""Endpoint REST Source Terdahulu dan set soal Gym dari source.

Semua endpoint wajib login (cookie sesi SSO) dan hanya menyentuh data milik
akun yang sedang login.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.db import get_session
from backend.dependencies import get_current_user
from backend.models.user import UserProfile
from backend.routers.catatan import _clean_filename, _clean_mime
from backend.schemas.catatan import OkResult
from backend.schemas.source import (
    GymSetList,
    GymSetOut,
    GymSetSave,
    GymSetSummary,
    SourceChatOut,
    SourceChatSave,
    SourceCreate,
    SourceList,
    SourceOut,
    SourceUpdate,
)
from backend.services import source as svc

router = APIRouter()

T = TypeVar("T")


def _run(action: Callable[[], T]) -> T:
    try:
        return action()
    except svc.SourceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


def _too_large() -> HTTPException:
    return HTTPException(
        status_code=413,
        detail={"code": "too_large", "message": "Ukuran berkas maksimal 25 MB."},
    )


# ---------- Source ----------


@router.get("", response_model=SourceList)
def get_sources(
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SourceList:
    items = svc.list_sources(session, user.username)
    return SourceList(sources=[SourceOut.from_model(i, with_content=False) for i in items])


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def post_source(
    payload: SourceCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SourceOut:
    return SourceOut.from_model(_run(lambda: svc.create_source(session, user.username, payload)))


@router.get("/{source_id}", response_model=SourceOut)
def get_source(
    source_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SourceOut:
    return SourceOut.from_model(_run(lambda: svc.get_source(session, user.username, source_id)))


@router.patch("/{source_id}", response_model=SourceOut)
def patch_source(
    source_id: int,
    payload: SourceUpdate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SourceOut:
    return SourceOut.from_model(
        _run(lambda: svc.update_source(session, user.username, source_id, payload))
    )


@router.delete("/{source_id}", response_model=OkResult)
def remove_source(
    source_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> OkResult:
    _run(lambda: svc.delete_source(session, user.username, source_id))
    return OkResult()


@router.put("/{source_id}/file", response_model=SourceOut)
async def put_file(
    source_id: int,
    request: Request,
    x_file_name: str = Header(default="source"),
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SourceOut:
    """Isi berkas dikirim sebagai body mentah; nama berkas di header X-File-Name."""

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > svc.MAX_SOURCE_BYTES:
        raise _too_large()
    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > svc.MAX_SOURCE_BYTES:
            raise _too_large()
        chunks.append(chunk)

    item = _run(
        lambda: svc.attach_file(
            session,
            user.username,
            source_id,
            filename=_clean_filename(x_file_name),
            mime=_clean_mime(request.headers.get("content-type")),
            data=b"".join(chunks),
        )
    )
    return SourceOut.from_model(item)


@router.get("/{source_id}/file")
def download_file(
    source_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    item = _run(lambda: svc.get_file(session, user.username, source_id))
    return Response(
        content=item.file_data,
        media_type=item.file_mime or "application/octet-stream",
        headers={
            # Selalu sebagai unduhan + sandbox, sama seperti lampiran Catatan.
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(item.file_name or 'source')}",
            "Content-Security-Policy": "sandbox",
        },
    )


# ---------- Set soal Gym dari source ----------


@router.get("/gym/sets", response_model=GymSetList)
def get_gym_sets(
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> GymSetList:
    sets = svc.list_gym_sets(session, user.username)
    return GymSetList(sets=[GymSetSummary.from_model(s) for s in sets])


@router.get("/{source_id}/gym-set", response_model=GymSetOut)
def get_gym_set(
    source_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> GymSetOut:
    return GymSetOut.from_model(_run(lambda: svc.get_gym_set(session, user.username, source_id)))


@router.put("/{source_id}/gym-set", response_model=GymSetOut)
def put_gym_set(
    source_id: int,
    payload: GymSetSave,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> GymSetOut:
    """Buat atau timpa set soal source ini (dari AI atau impor JSON)."""

    return GymSetOut.from_model(
        _run(lambda: svc.save_gym_set(session, user.username, source_id, payload))
    )


@router.delete("/{source_id}/gym-set", response_model=OkResult)
def remove_gym_set(
    source_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> OkResult:
    _run(lambda: svc.delete_gym_set(session, user.username, source_id))
    return OkResult()


# ---------- Sesi Chat Panda ----------


@router.get("/{source_id}/chat", response_model=SourceChatOut)
def get_chat(
    source_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SourceChatOut:
    """404 berarti Panda belum membaca source ini (tampilkan MULAI CHAT PANDA)."""

    return SourceChatOut.from_model(_run(lambda: svc.get_chat(session, user.username, source_id)))


@router.put("/{source_id}/chat", response_model=SourceChatOut)
def put_chat(
    source_id: int,
    payload: SourceChatSave,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SourceChatOut:
    """Simpan catatan baca (setelah MULAI CHAT PANDA) dan/atau riwayat chat."""

    return SourceChatOut.from_model(
        _run(lambda: svc.save_chat(session, user.username, source_id, payload))
    )


@router.delete("/{source_id}/chat", response_model=OkResult)
def remove_chat(
    source_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> OkResult:
    _run(lambda: svc.delete_chat(session, user.username, source_id))
    return OkResult()
