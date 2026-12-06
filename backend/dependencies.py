"""Dependency FastAPI yang dipakai lintas router."""

from fastapi import Depends, HTTPException, Request

from backend.config import Settings, get_settings
from backend.models.user import UserProfile
from backend.services.sessions import read_session_token


def get_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> UserProfile:
    """Ambil user dari cookie sesi JWT; tolak request tanpa sesi valid."""

    token = request.cookies.get(settings.cookie_name)
    user = read_session_token(token, settings)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "not_authenticated",
                "message": "Masuk dengan SSO UI untuk mengakses data akunmu.",
            },
        )
    return user
