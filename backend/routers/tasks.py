"""Endpoint REST untuk papan Tugas."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.config import Settings, get_settings
from backend.db import get_session
from backend.dependencies import get_current_user
from backend.models.user import UserProfile
from backend.schemas import (
    SceleSyncInfo,
    SceleSyncRequest,
    TaskCreate,
    TaskDeleteResult,
    TaskList,
    TaskResult,
    TaskSyncResult,
    TaskUpdate,
)
from backend.services.scele import (
    SceleAuthError,
    SceleError,
    SceleParseError,
    SceleUnavailableError,
    fetch_assignments,
    mock_assignments,
)
from backend.services.tasks import (
    create_task,
    delete_task,
    list_tasks,
    sync_scele_tasks,
    update_task,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "task_not_found",
            "message": "Tugas tidak ditemukan.",
        },
    )


def _scele_error(
    status_code: int,
    code: str,
    message: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


@router.get("/sync-scele", response_model=SceleSyncInfo)
def scele_sync_info(
    settings: Settings = Depends(get_settings),
) -> SceleSyncInfo:
    """Mode sync yang aktif, dipakai UI sebelum meminta password."""

    mock = settings.scele_mode == "mock"
    return SceleSyncInfo(
        mode=settings.scele_mode,
        requires_password=not mock,
        mock=mock,
    )


@router.post("/sync-scele", response_model=TaskSyncResult)
async def sync_scele_endpoint(
    payload: SceleSyncRequest,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TaskSyncResult:
    """Tarik assignment SCELE dan upsert ke tugas milik user yang login."""

    used_mock = False

    if settings.scele_mode == "mock":
        assignments = mock_assignments(settings.gym_timezone)
        used_mock = True
    else:
        password = (
            payload.password.get_secret_value() if payload.password else ""
        )
        if not password:
            raise _scele_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "scele_password_required",
                "Masukkan password SCELE untuk memulai sinkronisasi.",
            )

        try:
            assignments = await fetch_assignments(
                settings,
                payload.username or user.username,
                password,
            )
        except SceleAuthError:
            raise _scele_error(
                status.HTTP_401_UNAUTHORIZED,
                "scele_invalid_credentials",
                "Username atau password SCELE ditolak. Periksa kembali.",
            ) from None
        except SceleUnavailableError:
            if settings.scele_mode != "fallback":
                raise _scele_error(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "scele_unavailable",
                    "SCELE tidak dapat dihubungi. Coba lagi nanti.",
                ) from None
            assignments = mock_assignments(settings.gym_timezone)
            used_mock = True
        except SceleParseError as exc:
            # Pesan exception hanya berisi tahap yang gagal + pesan error
            # Moodle yang sudah dipotong; tidak pernah berisi kredensial.
            logger.warning("Sync SCELE gagal diparsing: %s", exc)
            raise _scele_error(
                status.HTTP_502_BAD_GATEWAY,
                "scele_parse_error",
                "Halaman SCELE tidak bisa dibaca. Coba lagi nanti.",
            ) from None
        except SceleError:
            raise _scele_error(
                status.HTTP_502_BAD_GATEWAY,
                "scele_failed",
                "Sinkronisasi SCELE gagal diproses.",
            ) from None
        finally:
            # Password tidak pernah keluar dari fungsi ini.
            password = ""
            del password

    outcome = sync_scele_tasks(
        session,
        user.username,
        assignments,
        timezone_name=settings.gym_timezone,
    )

    return TaskSyncResult(
        created=outcome.created,
        updated=outcome.updated,
        mock=used_mock,
        tasks=outcome.tasks,
    )


@router.get("", response_model=TaskList)
def get_tasks(
    matkul: str | None = Query(default=None, max_length=120),
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TaskList:
    """Daftar tugas milik user yang sedang login, opsional per matkul."""

    return TaskList(
        tasks=list_tasks(
            session,
            user.username,
            matkul=matkul,
            timezone_name=settings.gym_timezone,
        )
    )


@router.post("", response_model=TaskResult, status_code=status.HTTP_201_CREATED)
def create_task_endpoint(
    payload: TaskCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TaskResult:
    """Simpan tugas manual baru dengan status awal BELUM."""

    task = create_task(
        session,
        user.username,
        payload,
        timezone_name=settings.gym_timezone,
    )
    return TaskResult(task=task)


@router.patch("/{task_id}", response_model=TaskResult)
def update_task_endpoint(
    task_id: int,
    payload: TaskUpdate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TaskResult:
    """Ubah status atau detail tugas milik user yang sedang login."""

    task = update_task(
        session,
        user.username,
        task_id,
        payload,
        timezone_name=settings.gym_timezone,
    )
    if task is None:
        raise _not_found()
    return TaskResult(task=task)


@router.delete("/{task_id}", response_model=TaskDeleteResult)
def delete_task_endpoint(
    task_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> TaskDeleteResult:
    """Hapus tugas milik user yang sedang login."""

    if not delete_task(session, user.username, task_id):
        raise _not_found()
    return TaskDeleteResult(deleted_id=task_id)
