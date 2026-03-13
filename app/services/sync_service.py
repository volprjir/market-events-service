import logging
import time

from app.core.cache_keys import CacheKeys
from app.core.dto import SyncResultDto, ProviderFetchResultsDto, SyncStatus
from app.repositories.interfaces import CacheProtocol, EventRepositoryProtocol
from app.services.market_data_service import MarketDataService


class SyncService:
    def __init__(
            self,
            market_data_service: MarketDataService,
            event_repository: EventRepositoryProtocol,
            cache: CacheProtocol,
            sync_cooldown_seconds: int = 3600,
    ) -> None:
        self._sync_cooldown_seconds = sync_cooldown_seconds
        self._cache = cache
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
                last_sync: float | None = None
                try:
                    raw = await self._cache.get(CacheKeys.sync_last(symbol))
                    last_sync = float(raw) if raw is not None else None
                except Exception as exc:
                    self._logger.warning("Cache get failed for %s: %s", symbol, exc)
                if last_sync is not None and (time.time() - last_sync) < self._sync_cooldown_seconds:
                    self._logger.debug("Skipping %s (synced %.0fs ago)", symbol, time.time() - last_sync)
                    skipped.append(symbol)
                    continue
            symbols_to_sync.append(symbol)

        if not symbols_to_sync:
            return SyncResultDto(
                status=SyncStatus.COMPLETED,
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
            try:
                await self._cache.set(CacheKeys.sync_last(symbol), str(now), ttl_seconds=3600 * 24)
            except Exception as exc:
                self._logger.warning("Cache set failed for %s: %s", symbol, exc)
        try:
            await self._cache.delete_pattern(CacheKeys.events_query_pattern())
            self._logger.debug("Invalidated query cache after sync of %s", symbols_to_sync)
        except Exception as exc:
            self._logger.warning("Cache invalidation failed: %s", exc)
        return SyncResultDto(
            status=result.status,
            symbols_skipped=skipped,
            symbols_synced=symbols_to_sync,
            events_created=created,
            events_updated=updated,
            errors=result.errors,
        )
