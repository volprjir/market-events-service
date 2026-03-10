from typing import Protocol, runtime_checkable

from app.core.dto import EventDto


@runtime_checkable
class EventProviderProtocol(Protocol):
    """Structural contract that every market-event provider must satisfy.

    Any class that exposes a ``fetch_events`` coroutine with the correct
    signature is considered a valid provider — no explicit inheritance needed.
    The ``@runtime_checkable`` decorator allows ``isinstance`` checks at
    runtime (e.g. in tests or dependency-injection wiring).
    """

    async def fetch_events(self, symbols: list[str], days_ahead: int = 30) -> list[EventDto]:
        """Fetch upcoming market events for the given symbols.

        Args:
            symbols: Ticker symbols to query (e.g. ``["AAPL", "MSFT"]``).
            days_ahead: How many calendar days into the future to look.
                Defaults to ``30``.

        Returns:
            A list of normalised :class:`~app.core.dto.EventDto` instances.
            May be empty if no events are scheduled in the requested window.

        Raises:
            Exception: Concrete providers may raise provider-specific errors
                (e.g. ``RateLimitError``, ``ProviderUnavailableError``).
                Callers should handle or let them propagate to
                :class:`~app.services.sync_service.SyncService`.
        """
        ...
