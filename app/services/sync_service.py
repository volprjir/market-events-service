import logging
import time

from app.core.dto import SyncResultDto, ProviderFetchResultsDto
from app.repositories.interfaces import CacheRepositoryProtocol, EventRepositoryProtocol
from app.services.market_data_service import MarketDataService


class SyncService:
    def __init__(
            self,
            market_data_service: MarketDataService,
            event_repository: EventRepositoryProtocol,
            cache_repository: CacheRepositoryProtocol,
            sync_cooldown_seconds: int = 3600,
    ) -> None:
        self._sync_cooldown_seconds = sync_cooldown_seconds
        self._cache_repository = cache_repository
        self._market_data_service = market_data_service
        self._event_repository = event_repository
        self._logger = logging.getLogger(__name__)

    async def sync(
        self,
        symbols: list[str],
        force: bool,
    ) -> SyncResultDto:
        skipped: list[str] = []
        symbols_to_sync: list[str] = []
        for symbol in symbols:
            if not force:
                last_sync = await self._cache_repository.get_last_sync(symbol)
                if last_sync is not None and (time.time() - last_sync) < self._sync_cooldown_seconds:
                    self._logger.debug("Skipping %s (synced %.0fs ago)", symbol, time.time() - last_sync)
                    skipped.append(symbol)
                    continue
            symbols_to_sync.append(symbol)

        if not symbols_to_sync:
            return SyncResultDto(
                status="ok",
                symbols_synced=[],
                symbols_skipped=skipped,
                events_created=0,
                events_updated=0,
                errors=[],
            )

        result: ProviderFetchResultsDto = await self._market_data_service.fetch_data(
            symbols_to_sync
        )
        created, updated = await self._event_repository.upsert_events(result.data)
        now = time.time()
        for symbol in symbols_to_sync:
            await self._cache_repository.set_last_sync(symbol, now)
        return SyncResultDto(
            status=result.status,
            symbols_skipped=skipped,
            symbols_synced=symbols_to_sync,
            events_created=created,
            events_updated=updated,
            errors=result.errors,
        )
