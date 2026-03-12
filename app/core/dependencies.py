from typing import Annotated, AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.infrastructure.cache.redis_client import RedisCache
from app.repositories import CacheProtocol, CacheRepositoryProtocol, EventRepositoryProtocol
from app.repositories.event_repository import EventRepository
from app.repositories.cache_repository import CacheRepository
from app.services import ProviderAService, ProviderBService, MarketDataService, SyncService

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_cache_client() -> AsyncGenerator[CacheProtocol, None]:
    """Yields a RedisCache instance; closes the connection on teardown."""
    settings = get_settings()
    cache = RedisCache(settings.redis_url)
    try:
        yield cache
    finally:
        await cache.close()


async def get_event_repository(session: SessionDep) -> EventRepositoryProtocol:
    return EventRepository(session)


async def get_cache_repository(cache: RedisCache = Depends(get_cache_client)) -> CacheRepositoryProtocol:
    return CacheRepository(cache)


async def get_provider_a_service() -> ProviderAService:
    settings = get_settings()
    provider_a = ProviderAService(
        api_key=settings.provider_a_api_key,
        max_retries=settings.max_retries
    )
    return provider_a

async def get_provider_b_service() -> ProviderBService:
    settings = get_settings()
    provider_b = ProviderBService(
        api_key=settings.provider_b_api_key,
        max_retries=settings.max_retries,
        max_pages=settings.max_pages,
    )
    return provider_b

async def get_market_data_service(
        provider_a: ProviderAService = Depends(get_provider_a_service),
        provider_b: ProviderBService = Depends(get_provider_b_service)
) -> MarketDataService:
    return MarketDataService(provider_a, provider_b)


async def get_sync_service(
    event_repo: EventRepositoryProtocol = Depends(get_event_repository),
    cache_repo: CacheRepositoryProtocol = Depends(get_cache_repository),
    market_data_service: MarketDataService = Depends(get_market_data_service),
) -> SyncService:
    return SyncService(market_data_service, event_repo, cache_repo)
