from datetime import date
from typing import Any, Protocol, runtime_checkable

from app.core.dto import EventDto


class CacheProtocol(Protocol):
    async def get(self, key: str) -> Any | None: ...
    async def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None: ...
    async def delete(self, key: str) -> bool: ...
    async def delete_pattern(self, prefix: str) -> int: ...
    async def clear(self) -> None: ...
    async def size(self) -> int: ...
    async def close(self) -> None: ...


@runtime_checkable
class EventRepositoryProtocol(Protocol):
    """Structural contract for event persistence."""

    async def upsert_events(self, events: list[EventDto]) -> tuple[int, int]:
        """Upsert *events* and return ``(created, updated)`` counts."""
        ...

    async def list_events(
        self,
        symbols: list[str] | None = None,
        event_type: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[EventDto]:
        """Return events matching the given filters."""
        ...
