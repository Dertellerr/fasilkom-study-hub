"""Endpoint REST untuk Materi Dosen / Asdos (sinkron dari SCELE)."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.config import Settings, get_settings
from backend.db import get_session
from backend.dependencies import get_current_user
from backend.models.user import UserProfile
from backend.schemas.materi import (
    MateriImportFailure,
    MateriImportRequest,
    MateriImportResult,
    MateriList,
    MateriOut,
    MateriResult,
    MateriSyncResult,
    MateriUpdate,
    SceleLinkIn,
    SceleLinkList,
    SceleLinkResult,
)
from backend.schemas.tasks import SceleSyncInfo, SceleSyncRequest
from backend.services.materi import (
    download_requests,
    get_owned_materi,
    import_downloads,
    importable,
    last_synced,
    list_materi,
    mock_downloads,
    set_done,
    sync_materi,
)
from backend.services.scele import (
    SceleAuthError,
    SceleError,
    SceleParseError,
    SceleUnavailableError,
)
from backend.services.scele_link import (
    SceleLinkError,
    create_link,
    delete_link,
    list_links,
    update_link,
)
from backend.services.scele_materi import download_materi, fetch_materi, mock_materi

logger = logging.getLogger(__name__)

router = APIRouter()


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


@router.get("/sync-scele", response_model=SceleSyncInfo)
def materi_sync_info(settings: Settings = Depends(get_settings)) -> SceleSyncInfo:
    """Mode sync yang aktif, dipakai UI sebelum meminta password."""

    mock = settings.scele_mode == "mock"
    return SceleSyncInfo(mode=settings.scele_mode, requires_password=not mock, mock=mock)


@router.post("/sync-scele", response_model=MateriSyncResult)
async def sync_materi_endpoint(
    payload: SceleSyncRequest,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> MateriSyncResult:
    """Tarik seluruh materi course SCELE yang sedang berjalan."""

    used_mock = False
    if settings.scele_mode == "mock":
        result = mock_materi(settings.scele_base_url)
        used_mock = True
    else:
        password = payload.password.get_secret_value() if payload.password else ""
        if not password:
            raise _error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "scele_password_required",
                "Masukkan password SCELE untuk memulai sinkronisasi.",
            )
        try:
            result = await fetch_materi(
                settings,
                payload.username or user.username,
                password,
            )
        except SceleAuthError:
            raise _error(
                status.HTTP_401_UNAUTHORIZED,
                "scele_invalid_credentials",
                "Username atau password SCELE ditolak. Periksa kembali.",
            ) from None
        except SceleUnavailableError:
            if settings.scele_mode != "fallback":
                raise _error(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "scele_unavailable",
                    "SCELE tidak dapat dihubungi. Coba lagi nanti.",
                ) from None
            result = mock_materi(settings.scele_base_url)
            used_mock = True
        except SceleParseError as exc:
            logger.warning("Sync materi SCELE gagal diparsing: %s", exc)
            raise _error(
                status.HTTP_502_BAD_GATEWAY,
                "scele_parse_error",
                "Halaman SCELE tidak bisa dibaca. Coba lagi nanti.",
            ) from None
        except SceleError:
            raise _error(
                status.HTTP_502_BAD_GATEWAY,
                "scele_failed",
                "Sinkronisasi materi SCELE gagal diproses.",
            ) from None
        finally:
            password = ""
            del password

    outcome = sync_materi(session, user.username, result)
    return MateriSyncResult(
        created=outcome.created,
        updated=outcome.updated,
        removed=outcome.removed,
        courses=len(result.synced_course_ids),
        failed_courses=result.failed_courses,
        mock=used_mock,
        items=outcome.items,
        last_synced_at=last_synced(outcome.items),
    )


@router.post("/import", response_model=MateriImportResult)
async def import_materi_endpoint(
    payload: MateriImportRequest,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> MateriImportResult:
    """Unduh materi terpilih dari SCELE lalu simpan ke Source (sub SCELE)."""

    items = get_owned_materi(session, user.username, payload.ids)
    if not items:
        raise _error(
            status.HTTP_404_NOT_FOUND,
            "materi_not_found",
            "Materi tidak ditemukan.",
        )

    failed = [
        MateriImportFailure(
            id=item.id,
            title=item.title,
            message="Hanya berkas PDF/DOCX/PPT/ZIP/TEKS dan halaman yang bisa disimpan.",
        )
        for item in items
        if not importable(item)
    ]
    targets = [item for item in items if importable(item) and item.source_id is None]
    already = [item for item in items if importable(item) and item.source_id is not None]

    used_mock = False
    downloads = []
    if targets:
        if settings.scele_mode == "mock":
            downloads = mock_downloads(targets)
            used_mock = True
        else:
            password = payload.password.get_secret_value() if payload.password else ""
            if not password:
                raise _error(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    "scele_password_required",
                    "Masukkan password SCELE untuk mengunduh materi.",
                )
            try:
                downloads = await download_materi(
                    settings,
                    payload.username or user.username,
                    password,
                    download_requests(targets),
                )
            except SceleAuthError:
                raise _error(
                    status.HTTP_401_UNAUTHORIZED,
                    "scele_invalid_credentials",
                    "Username atau password SCELE ditolak. Periksa kembali.",
                ) from None
            except SceleUnavailableError:
                raise _error(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "scele_unavailable",
                    "SCELE tidak dapat dihubungi. Coba lagi nanti.",
                ) from None
            except SceleError:
                raise _error(
                    status.HTTP_502_BAD_GATEWAY,
                    "scele_failed",
                    "Materi SCELE gagal diunduh.",
                ) from None
            finally:
                password = ""
                del password

    imported, import_failed = import_downloads(
        session, user.username, targets, downloads
    )
    return MateriImportResult(
        imported=imported + [MateriOut.from_item(item) for item in already],
        failed=failed + import_failed,
        mock=used_mock,
    )


@router.get("/links", response_model=SceleLinkList)
def get_links(
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> SceleLinkList:
    """Link kursus SCELE per matkul milik akun ini + saran dari hasil sync."""

    return list_links(session, user.username, settings.scele_base_url)


@router.post("/links", response_model=SceleLinkResult, status_code=status.HTTP_201_CREATED)
def post_link(
    payload: SceleLinkIn,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SceleLinkResult:
    try:
        return SceleLinkResult(link=create_link(session, user.username, payload))
    except SceleLinkError as exc:
        raise _error(exc.status_code, exc.code, exc.message) from None


@router.put("/links/{link_id}", response_model=SceleLinkResult)
def put_link(
    link_id: int,
    payload: SceleLinkIn,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SceleLinkResult:
    try:
        return SceleLinkResult(link=update_link(session, user.username, link_id, payload))
    except SceleLinkError as exc:
        raise _error(exc.status_code, exc.code, exc.message) from None


@router.delete("/links/{link_id}")
def remove_link(
    link_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, bool]:
    try:
        delete_link(session, user.username, link_id)
    except SceleLinkError as exc:
        raise _error(exc.status_code, exc.code, exc.message) from None
    return {"ok": True}


@router.get("", response_model=MateriList)
def get_materi(
    matkul: str | None = Query(default=None, max_length=120),
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> MateriList:
    items = list_materi(session, user.username, matkul=matkul)
    return MateriList(items=items, last_synced_at=last_synced(items))


@router.patch("/{item_id}", response_model=MateriResult)
def update_materi(
    item_id: int,
    payload: MateriUpdate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> MateriResult:
    """Tandai materi sudah/belum dipelajari."""

    item = set_done(session, user.username, item_id, payload.done)
    if item is None:
        raise _error(
            status.HTTP_404_NOT_FOUND,
            "materi_not_found",
            "Materi tidak ditemukan.",
        )
    return MateriResult(item=item)
