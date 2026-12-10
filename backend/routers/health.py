from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from backend.config import Settings, get_settings
from backend.db import check_database

router = APIRouter()


@router.get("/health")
def health(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    ok, _hint = check_database(settings)
    return {
        "status": "ok",
        "mode": settings.auth_mode,
        "database": "ok" if ok else "error",
    }


@router.get("/health/db")
def health_database(settings: Settings = Depends(get_settings)):
    """Diagnosis koneksi database tanpa menghentikan service."""

    ok, hint = check_database(settings)
    if ok:
        return {"status": "ok", "database": "ok"}

    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "database": "error",
            "detail": hint,
        },
    )
