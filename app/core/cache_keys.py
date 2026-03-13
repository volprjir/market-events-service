import uuid
from datetime import date


class CacheKeys:
    _EVENTS_QUERY_PREFIX = "events:query"
    _EVENT_BY_ID_PREFIX = "events:id"
    _SYNC_LAST_PREFIX = "sync:last"

    @staticmethod
    def event_query(
        symbols: list[str] | None,
        event_type: str | None,
        from_date: date | None,
        to_date: date | None,
        limit: int = 50,
        offset: int = 0,
    ) -> str:
        symbols_str = ",".join(sorted(symbols)) if symbols else ""
        return (
            f"{CacheKeys._EVENTS_QUERY_PREFIX}:{symbols_str}:{event_type or ''}:"
            f"{from_date or ''}:{to_date or ''}:{limit}:{offset}"
        )

    @staticmethod
    def event_by_id(event_id: uuid.UUID) -> str:
        return f"{CacheKeys._EVENT_BY_ID_PREFIX}:{event_id}"

    @staticmethod
    def sync_last(symbol: str) -> str:
        return f"{CacheKeys._SYNC_LAST_PREFIX}:{symbol}"

    @classmethod
    def events_query_pattern(cls) -> str:
        """Prefix used to invalidate all query-cache entries."""
        return f"{cls._EVENTS_QUERY_PREFIX}:"
