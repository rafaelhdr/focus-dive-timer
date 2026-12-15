from fastapi import APIRouter

from .integrations.router import router as integrations_router
from .preferences import router as preferences_router
from .timer import router as timer_router
from .users import router as users_router
from .ws_ticket import router as ws_ticket_router

router = APIRouter(prefix="/v1")

router.include_router(users_router, prefix="/users")
router.include_router(ws_ticket_router, prefix="/users")
router.include_router(preferences_router, prefix="/preferences")
router.include_router(integrations_router, prefix="/integrations")
router.include_router(timer_router, prefix="/timer")
