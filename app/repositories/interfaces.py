from typing import Protocol, runtime_checkable

from app.core.dto import EventDto


@runtime_checkable
class CacheRepositoryProtocol(Protocol):
    """Structural contract for a sync-timestamp cache."""

    async def get_last_sync(self, symbol: str) -> float | None:
        """Return the Unix timestamp of the last sync for *symbol*, or ``None``."""
        ...

    async def set_last_sync(self, symbol: str, timestamp: float) -> None:
        """Persist *timestamp* as the last-sync time for *symbol*."""
        ...


@runtime_checkable
class EventRepositoryProtocol(Protocol):
    """Structural contract for event persistence."""

    async def upsert_events(self, events: list[EventDto]) -> tuple[int, int]:
        """Upsert *events* and return ``(created, updated)`` counts."""
        ...
