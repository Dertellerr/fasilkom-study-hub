"""Entry point FastAPI STucil."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import DEFAULT_DEV_SECRET, get_settings
from backend.routers import auth_router, health_router

logger = logging.getLogger("stucil")

settings = get_settings()
settings.validate_runtime()

logger.info("Mode autentikasi: %s", settings.auth_mode)
if settings.auth_mode == "mock":
    logger.warning(
        "AUTH_MODE=mock aktif: login TIDAK memeriksa akun SSO UI. "
        "Jangan pakai di produksi."
    )
if settings.session_secret == DEFAULT_DEV_SECRET and not settings.is_production:
    logger.warning(
        "SESSION_SECRET masih memakai nilai contoh. Isi SESSION_SECRET acak "
        "sebelum deploy."
    )

app = FastAPI(
    title="STucil API",
    description="Backend autentikasi dan data akademik STucil.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Accept", "Content-Type", "X-Requested-With"],
)

app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
app.include_router(health_router, prefix="/api", tags=["health"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)

    if request.url.path.startswith("/api/auth"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"

    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Kembalikan error validasi tanpa menggemakan input mentah.

    FastAPI secara default menyertakan `input` di setiap error. Untuk request
    login, nilai itu bisa berisi password, jadi bagian tersebut dibuang.
    """

    errors = [
        {
            "type": error.get("type", "value_error"),
            "loc": list(error.get("loc", ())),
            "msg": error.get("msg", "Input tidak valid."),
        }
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/")
def root() -> dict[str, str]:
    return {
        "name": "STucil API",
        "docs": "/docs",
        "health": "/api/health",
    }
