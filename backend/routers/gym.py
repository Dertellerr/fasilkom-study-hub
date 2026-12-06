"""Endpoint REST untuk fitur Soal / Gym."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.config import Settings, get_settings
from backend.db import get_session
from backend.dependencies import get_current_user
from backend.models.user import UserProfile
from backend.schemas import GymAttemptCreate, GymAttemptOut, GymAttemptResult, GymSummary
from backend.services.gym import build_summary, record_attempt

router = APIRouter()


@router.get("/summary", response_model=GymSummary)
def gym_summary(
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> GymSummary:
    """Ringkasan minggu ini, akurasi, streak, dan latihan terakhir."""

    return build_summary(
        session,
        user.username,
        timezone_name=settings.gym_timezone,
    )


@router.post(
    "/attempts",
    response_model=GymAttemptResult,
    status_code=status.HTTP_201_CREATED,
)
def create_gym_attempt(
    payload: GymAttemptCreate,
    user: UserProfile = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> GymAttemptResult:
    """Simpan hasil satu sesi latihan milik user yang sedang login."""

    attempt = record_attempt(
        session,
        user.username,
        payload,
        npm=user.npm,
        timezone_name=settings.gym_timezone,
    )
    return GymAttemptResult(attempt=GymAttemptOut.from_attempt(attempt))
