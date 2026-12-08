"""Endpoint REST untuk fitur Jadwal Kuliah.

Semua endpoint jadwal wajib login (cookie sesi SSO) dan hanya menyentuh data
milik akun yang sedang login. Sinkronisasi SLCM meminta password SSO UI sekali
per request; password tidak disimpan di mana pun.
"""

from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.config import Settings, get_settings
from backend.db import get_session
from backend.dependencies import get_current_user
from backend.models.user import UserProfile
from backend.schemas import (
    ScheduleCreate,
    ScheduleDeleteResult,
    ScheduleList,
    ScheduleResult,
    ScheduleSyncResult,
    ScheduleUpdate,
    SlcmSyncInfo,
    SlcmSyncRequest,
)
from backend.services.jadwal import (
    create_schedule,
    current_term,
    delete_schedule,
    last_synced_at,
    list_schedules,
    sync_slcm_schedules,
    update_schedule,
)
from backend.services.slcm import (
    SlcmAuthError,
    SlcmError,
    SlcmParseError,
    SlcmSessionError,
    SlcmUnavailableError,
    fetch_schedule,
    mock_schedule,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _schedule_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "schedule_not_found",
            "message": "Jadwal tidak ditemukan.",
        },
    )


def _slcm_error(
    status_code: int,
    code: str,
    message: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


@router.get("/sync-slcm", response_model=SlcmSyncInfo)
def slcm_sync_info(
    settings: Settings = Depends(get_settings),
) -> SlcmSyncInfo:
    """Mode sync yang aktif, dipakai UI sebelum meminta password."""

    mock = settings.slcm_mode == "mock"
    return SlcmSyncInfo(
        mode=settings.slcm_mode,
        requires_password=not mock,
        mock=mock,
    )


@router.post("/sync-slcm", response_model=ScheduleSyncResult)
async def sync_slcm_endpoint(
    payload: SlcmSyncRequest,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> ScheduleSyncResult:
    """Tarik jadwal SLCM dan upsert ke jadwal milik user yang login."""

    used_mock = False
    term: str | None = None

    if settings.slcm_mode == "mock":
        parsed = mock_schedule()
        used_mock = True
    else:
        password = (
            payload.password.get_secret_value() if payload.password else ""
        )
        if not password:
            raise _slcm_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "slcm_password_required",
                "Masukkan password SSO UI untuk memulai sinkronisasi SLCM.",
            )

        try:
            parsed = await fetch_schedule(
                settings,
                payload.username or user.username,
                password,
            )
        except SlcmSessionError:
            raise _slcm_error(
                status.HTTP_401_UNAUTHORIZED,
                "slcm_session_expired",
                "Sesi SLCM tidak aktif. Masukkan password SSO UI sekali lagi "
                "untuk menyinkronkan.",
            ) from None
        except SlcmAuthError:
            raise _slcm_error(
                status.HTTP_401_UNAUTHORIZED,
                "slcm_invalid_credentials",
                "Username atau password SSO UI ditolak. Periksa kembali.",
            ) from None
        except SlcmUnavailableError:
            if settings.slcm_mode != "fallback":
                raise _slcm_error(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "slcm_unavailable",
                    "SLCM tidak dapat dihubungi. Coba lagi nanti.",
                ) from None
            parsed = mock_schedule()
            used_mock = True
        except SlcmParseError as exc:
            # Pesan exception hanya berisi tahap yang gagal; tidak pernah
            # memuat kredensial atau token.
            logger.warning("Sync SLCM gagal diparsing: %s", exc)
            raise _slcm_error(
                status.HTTP_502_BAD_GATEWAY,
                "slcm_parse_error",
                "Struktur data jadwal SLCM tidak bisa dibaca. Coba lagi nanti.",
            ) from None
        except SlcmError:
            raise _slcm_error(
                status.HTTP_502_BAD_GATEWAY,
                "slcm_failed",
                "Sinkronisasi SLCM gagal diproses.",
            ) from None
        finally:
            # Password tidak pernah keluar dari fungsi ini.
            password = ""
            del password

    outcome = sync_slcm_schedules(
        session,
        user.username,
        parsed.items,
        term=parsed.term,
    )
    term = outcome.term

    return ScheduleSyncResult(
        created=outcome.created,
        updated=outcome.updated,
        deleted=outcome.deleted,
        mock=used_mock,
        term=term,
        last_synced_at=outcome.last_synced_at,
        schedules=outcome.schedules,
    )


@router.get("", response_model=ScheduleList)
def get_schedules(
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> ScheduleList:
    """Daftar jadwal milik user yang sedang login."""

    return ScheduleList(
        schedules=list_schedules(session, user.username),
        last_synced_at=last_synced_at(session, user.username),
        term=current_term(session, user.username),
        mock=settings.slcm_mode == "mock",
    )


@router.post(
    "",
    response_model=ScheduleResult,
    status_code=status.HTTP_201_CREATED,
)
def create_schedule_endpoint(
    payload: ScheduleCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> ScheduleResult:
    """Simpan jadwal manual baru."""

    today = datetime.now(ZoneInfo(settings.gym_timezone)).date()
    schedule = create_schedule(session, user.username, payload, today=today)
    return ScheduleResult(schedule=schedule)


@router.patch("/{schedule_id}", response_model=ScheduleResult)
def update_schedule_endpoint(
    schedule_id: int,
    payload: ScheduleUpdate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ScheduleResult:
    """Ubah detail jadwal milik user yang sedang login."""

    try:
        schedule = update_schedule(
            session,
            user.username,
            schedule_id,
            payload,
        )
    except ValueError as exc:
        raise _slcm_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "schedule_invalid_time",
            str(exc),
        ) from None

    if schedule is None:
        raise _schedule_not_found()
    return ScheduleResult(schedule=schedule)


@router.delete("/{schedule_id}", response_model=ScheduleDeleteResult)
def delete_schedule_endpoint(
    schedule_id: int,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ScheduleDeleteResult:
    """Hapus jadwal milik user yang sedang login."""

    if not delete_schedule(session, user.username, schedule_id):
        raise _schedule_not_found()
    return ScheduleDeleteResult(deleted_id=schedule_id)
