import logging
import uuid
from datetime import date

from app.core.cache_keys import CacheKeys
from app.core.dto import EventDto
from app.repositories.interfaces import CacheProtocol, EventRepositoryProtocol


class EventQueryService:
    def __init__(
        self,
        event_repository: EventRepositoryProtocol,
        cache: CacheProtocol,
        cache_ttl_seconds: int = 60,
    ) -> None:
        self._event_repository = event_repository
        self._cache = cache
        self._cache_ttl_seconds = cache_ttl_seconds
        self._logger = logging.getLogger(__name__)

    async def list_events(
        self,
        symbols: list[str] | None = None,
        event_type: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[EventDto]:
        key = CacheKeys.event_query(symbols, event_type, from_date, to_date)

        try:
            cached = await self._cache.get(key)
            if cached is not None:
                self._logger.debug("cache hit: %s", key)
                return [EventDto(**item) for item in cached]
        except Exception as exc:
            self._logger.warning("cache get failed, falling back to DB: %s", exc)

        self._logger.debug("cache miss, querying DB: %s", key)
        events = await self._event_repository.list_events(
            symbols=symbols,
            event_type=event_type,
            from_date=from_date,
            to_date=to_date,
        )

        try:
            payload = [e.model_dump(mode="json") for e in events]
            await self._cache.set(key, payload, ttl_seconds=self._cache_ttl_seconds)
            self._logger.debug("cached %d events under key %s", len(events), key)
        except Exception as exc:
            self._logger.warning("cache set failed: %s", exc)

        return events

    async def get_event_by_id(self, event_id: uuid.UUID) -> EventDto | None:
        key = CacheKeys.event_by_id(event_id)

        try:
            cached = await self._cache.get(key)
            if cached is not None:
                self._logger.debug("cache hit: %s", key)
                return EventDto(**cached)
        except Exception as exc:
            self._logger.warning("cache get failed, falling back to DB: %s", exc)

        self._logger.debug("cache miss, querying DB: %s", key)
        event = await self._event_repository.get_event_by_id(event_id)
        if event is None:
            return None

        try:
            await self._cache.set(key, event.model_dump(mode="json"), ttl_seconds=self._cache_ttl_seconds)
            self._logger.debug("cached event under key %s", key)
        except Exception as exc:
            self._logger.warning("cache set failed: %s", exc)

        return event
