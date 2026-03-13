import logging
import uuid
from datetime import date

from app.core.cache_keys import CacheKeys
from app.core.dto import CacheResultDto, EventDto, EventListResultDto
from app.repositories.interfaces import CacheProtocol, EventRepositoryProtocol


class EventQueryService:
    def __init__(
        self,
        event_repository: EventRepositoryProtocol,
        cache: CacheProtocol,
    ) -> None:
        self._event_repository = event_repository
        self._cache = cache
        self._logger = logging.getLogger(__name__)

    async def list_events(
        self,
        symbols: list[str] | None = None,
        event_type: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> EventListResultDto:
        key = CacheKeys.event_query(symbols, event_type, from_date, to_date, limit, offset)

        try:
            cached = await self._cache.get(key)
            if cached is not None:
                self._logger.debug("cache hit: %s", key)
                return EventListResultDto(
                    data=[EventDto(**item) for item in cached["data"]],
                    total=cached["total"],
                    cache_hit=True,
                )
        except Exception as exc:
            self._logger.warning("cache get failed, falling back to DB: %s", exc)

        self._logger.debug("cache miss, querying DB: %s", key)
        events, total = await self._event_repository.list_events(
            symbols=symbols,
            event_type=event_type,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
            offset=offset,
        )

        try:
            payload = {"data": [e.model_dump(mode="json") for e in events], "total": total}
            await self._cache.set(key, payload)
            self._logger.debug("cached %d events (total=%d) under key %s", len(events), total, key)
        except Exception as exc:
            self._logger.warning("cache set failed: %s", exc)

        return EventListResultDto(data=events, total=total, cache_hit=False)

    async def get_event_by_id(self, event_id: uuid.UUID) -> CacheResultDto:
        key = CacheKeys.event_by_id(event_id)

        try:
            cached = await self._cache.get(key)
            if cached is not None:
                self._logger.debug("cache hit: %s", key)
                return CacheResultDto(data=EventDto(**cached), cache_hit=True)
        except Exception as exc:
            self._logger.warning("cache get failed, falling back to DB: %s", exc)

        self._logger.debug("cache miss, querying DB: %s", key)
        event = await self._event_repository.get_event_by_id(event_id)
        if event is None:
            return CacheResultDto(data=None, cache_hit=False)

        try:
            await self._cache.set(key, event.model_dump(mode="json"))
            self._logger.debug("cached event under key %s", key)
        except Exception as exc:
            self._logger.warning("cache set failed: %s", exc)

        return CacheResultDto(data=event, cache_hit=False)
