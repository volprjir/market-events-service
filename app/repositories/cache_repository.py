import logging

from app.repositories import CacheRepositoryProtocol


class CacheRepository(CacheRepositoryProtocol):
    def __init__(self, cache) -> None:
        self._cache = cache
        self._logger = logging.getLogger(__name__)
        self._sync_key_prefix = "sync:last"

    async def get_last_sync(self, symbol: str) -> float | None:
        try:
            val: str | None = await self._cache.get(f"{self._sync_key_prefix}:{symbol}")
            return float(val) if val is not None else None
        except Exception as exc:
            self._logger.warning("Cache get_last_sync failed: %s", exc)
            return None

    async def set_last_sync(self, symbol: str, timestamp: float) -> None:
        try:
            await self._cache.set(f"{self._sync_key_prefix}:{symbol}", str(timestamp), ex=3600 * 24)
        except Exception as exc:
            self._logger.warning("Cache set_last_sync failed: %s", exc)