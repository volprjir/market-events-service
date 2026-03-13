import asyncio
import logging

from app.core.dto import EventDto, ProviderFetchResultsDto, SyncStatus
from app.services.interfaces import EventProviderProtocol


class MarketDataService:
    """Orchestrates concurrent event fetching from two providers and merges the results.

    Both providers are queried in parallel via :func:`asyncio.gather`.  If one
    provider fails the other's data is still returned; only when *both* fail is
    a :class:`RuntimeError` raised.  Overlapping events (same symbol, event
    type, and date) are deduplicated with Provider A's details taking
    precedence.

    Args:
        provider_a: Primary event provider.  Its details win on conflict.
        provider_b: Secondary event provider.  Its unique fields are merged
            in as supplementary data when an event also exists in Provider A.
    """

    def __init__(self, provider_a: EventProviderProtocol, provider_b: EventProviderProtocol) -> None:
        self._logger = logging.getLogger(__name__)
        self._provider_a = provider_a
        self._provider_b = provider_b

    def deduplicate(
            self,
            provider_a_data: list[EventDto],
            provider_b_data: list[EventDto],
    ) -> list[EventDto]:
        """Merge two event lists, deduplicating by ``(symbol, event_type, event_date)``.

        Merge semantics when the same real-world event appears in both lists:

        * Provider A's scalar fields (``symbol``, ``event_type``, ``event_date``,
          ``title``) are kept unchanged.
        * ``details`` are merged — Provider B's keys are added first, then
          Provider A's keys are overlaid, so Provider A wins on any conflict.

        Time complexity: O(n + m) where n and m are the lengths of the two lists.

        Args:
            provider_a_data: Events from the primary provider.
            provider_b_data: Events from the secondary provider.

        Returns:
            Deduplicated list containing every unique event.  Order is
            insertion-order stable: Provider A events appear first, followed
            by Provider B events that had no counterpart in Provider A.
        """
        seen = {}

        for event in provider_a_data:
            key = (event.symbol, event.event_type, event.event_date)
            seen[key] = event

        for event in provider_b_data:
            key = (event.symbol, event.event_type, event.event_date)
            if key in seen:
                existing = seen[key]
                # Supplement Provider A details with any extra fields from Provider B.
                merged_details = {**event.details, **existing.details}
                seen[key] = existing.model_copy(update={"details": merged_details})
                self._logger.debug(
                    "Deduplicated event: symbol=%s type=%s date=%s",
                    event.symbol, event.event_type, event.event_date,
                )
            else:
                seen[key] = event

        return list(seen.values())

    async def fetch_data(self, symbols: list[str], days_ahead: int = 30) -> ProviderFetchResultsDto:
        """Concurrently fetch events from both providers and return a merged, deduplicated result.

        Both providers are awaited in parallel.  Individual provider failures
        are isolated — the healthy provider's data is still returned and the
        error is captured in the result envelope.  Only when *both* providers
        fail is a :class:`RuntimeError` raised.

        Args:
            symbols: Ticker symbols to query (e.g. ``["AAPL", "MSFT"]``).
            days_ahead: How many calendar days into the future to look.
                Defaults to ``30``.

        Returns:
            A :class:`~app.core.dto.ProviderFetchResultsDto` containing:

            * ``status`` — ``"ok"`` when both providers succeeded,
              ``"partial"`` when one provider failed but data is still
              available.
            * ``errors`` — list of human-readable error strings, one per
              failed provider.  Empty on full success.
            * ``data`` — merged and deduplicated
              :class:`~app.core.dto.EventDto` list from all providers that
              responded successfully.

        Raises:
            RuntimeError: If *both* providers raise an exception, indicating
                a total loss of market-event data.
        """
        results = await asyncio.gather(
            self._provider_a.fetch_events(symbols, days_ahead),
            self._provider_b.fetch_events(symbols, days_ahead),
            return_exceptions=True,
        )
        provider_a_data = results[0] if not isinstance(results[0], BaseException) else []
        provider_b_data = results[1] if not isinstance(results[1], BaseException) else []
        errors = []

        if isinstance(results[0], BaseException):
            self._logger.error("Provider A failed: %s", results[0], exc_info=results[0])
            errors.append(
                f"Provider A: {results[0]}"
            )
        if isinstance(results[1], BaseException):
            self._logger.error("Provider B failed: %s", results[1], exc_info=results[1])
            errors.append(
                f"Provider B: {results[1]}"
            )
        if not provider_a_data and not provider_b_data:
            raise RuntimeError("All providers failed.")

        return ProviderFetchResultsDto(
            status=SyncStatus.PARTIAL if errors else SyncStatus.COMPLETED,
            errors=errors,
            data=self.deduplicate(provider_a_data, provider_b_data),
        )
