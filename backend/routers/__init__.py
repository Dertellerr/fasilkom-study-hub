from .auth import router as auth_router
from .catatan import router as catatan_router
from .gym import router as gym_router
from .health import router as health_router

__all__ = ["auth_router", "catatan_router", "gym_router", "health_router"]
