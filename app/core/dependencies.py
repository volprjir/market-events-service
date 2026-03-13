from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.infrastructure.cache.redis_client import RedisCache
from app.repositories.event_repository import EventRepository
from app.repositories.interfaces import CacheProtocol, EventRepositoryProtocol
from app.services.event_query_service import EventQueryService
from app.services.health_service import HealthService
from app.services.market_data_service import MarketDataService
from app.services.provider_a_service import ProviderAService
from app.services.provider_b_service import ProviderBService
from app.services.sync_service import SyncService

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@lru_cache
def get_cache_client() -> CacheProtocol:
    """Returns the app-level RedisCache singleton (connection pool is managed by the client)."""
    settings = get_settings()
    return RedisCache(settings.redis_url, default_ttl_seconds=settings.cache_ttl_seconds)


async def get_event_repository(session: SessionDep) -> EventRepositoryProtocol:
    return EventRepository(session)


@lru_cache
def get_provider_a_service() -> ProviderAService:
    settings = get_settings()
    return ProviderAService(
        api_key=settings.provider_a_api_key,
        max_retries=settings.max_retries,
    )


@lru_cache
def get_provider_b_service() -> ProviderBService:
    settings = get_settings()
    return ProviderBService(
        api_key=settings.provider_b_api_key,
        max_retries=settings.max_retries,
        max_pages=settings.max_pages,
    )


def get_market_data_service(
    provider_a: ProviderAService = Depends(get_provider_a_service),
    provider_b: ProviderBService = Depends(get_provider_b_service),
) -> MarketDataService:
    return MarketDataService(provider_a, provider_b)


async def get_event_query_service(
    event_repo: EventRepositoryProtocol = Depends(get_event_repository),
    cache: CacheProtocol = Depends(get_cache_client),
) -> EventQueryService:
    return EventQueryService(event_repo, cache)


async def get_health_service(
    session: SessionDep,
    cache: CacheProtocol = Depends(get_cache_client),
) -> HealthService:
    return HealthService(cache, session)


async def get_sync_service(
    event_repo: EventRepositoryProtocol = Depends(get_event_repository),
    cache: CacheProtocol = Depends(get_cache_client),
    market_data_service: MarketDataService = Depends(get_market_data_service),
) -> SyncService:
    settings = get_settings()
    return SyncService(
        market_data_service,
        event_repo,
        cache,
        sync_cooldown_seconds=settings.sync_cooldown_seconds,
    )
