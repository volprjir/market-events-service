from fastapi import APIRouter, Depends

from app.api.v1.schemas import HealthResponse
from app.core.dependencies import get_health_service
from app.services.health_service import HealthService

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check(service: HealthService = Depends(get_health_service)) -> HealthResponse:
    result = await service.check()
    return HealthResponse(**result.model_dump())
