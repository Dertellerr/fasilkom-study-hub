import logging

from .auth import router as auth_router
from .catatan import router as catatan_router
from .gym import router as gym_router
from .health import router as health_router
from .source import router as source_router
from .jadwal import router as jadwal_router
from .materi import router as materi_router

logger = logging.getLogger(__name__)

try:
    from .tasks import router as tasks_router
except Exception:  # noqa: BLE001
    # Fitur Tugas tidak boleh mematikan login SSO bila dependensinya belum
    # terpasang di venv. Route /api/tasks akan tidak tersedia (404), tetapi
    # /api/auth tetap berfungsi.
    logger.exception(
        "Router Tugas gagal dimuat; login SSO tetap diaktifkan."
    )
    tasks_router = None  # type: ignore[assignment]

__all__ = [
    "auth_router",
    "catatan_router",
    "gym_router",
    "health_router", "source_router",
    "jadwal_router",
    "materi_router",
    "tasks_router",
]
