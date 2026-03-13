from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.api.v1.routes import router as v1_router

router = APIRouter(prefix="/api")

router.include_router(health_router, prefix="/v1")
router.include_router(v1_router, prefix="/v1")
