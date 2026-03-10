import asyncio
import logging
from datetime import date

from app.core.dto import EventDto
from providers.provider_a import ProviderA, RateLimitError, ProviderUnavailableError


class ProviderAService:
    """Adapter that fetches and normalises events from Provider A.

    Provider A returns a flat JSON list.  This service translates that
    format into the unified :class:`~app.core.dto.EventDto` schema and
    handles the provider's known failure modes transparently.

    Args:
        api_key: Authentication credential for the Provider A API.
        max_retries: Maximum number of attempts before propagating an
            unrecoverable error to the caller.
    """

    def __init__(self, api_key: str, max_retries: int) -> None:
        self._logger = logging.getLogger(__name__)
        self._api_key = api_key
        self._max_retries = max_retries

    def _normalize(self, raw: dict) -> EventDto:
        """Convert a single Provider A raw event dict into an :class:`~app.core.dto.EventDto`.

        Provider A field mapping:

        +-----------------+----------------------+
        | Provider A key  | EventDto field       |
        +=================+======================+
        | ``ticker``      | ``symbol``           |
        | ``type``        | ``event_type``       |
        | ``date``        | ``event_date``       |
        | ``title``       | ``title``            |
        | ``details``     | ``details``          |
        | ``metadata``    | ``details.source_metadata`` |
        +-----------------+----------------------+

        Args:
            raw: A single raw event dict as returned by ``ProviderA.fetch_events``.

        Returns:
            A normalised :class:`~app.core.dto.EventDto`.  Symbol and
            event_type are upper- and lower-cased respectively by the
            DTO's field validators.
        """
        raw_date = raw["date"]
        if isinstance(raw_date, str):
            event_date = date.fromisoformat(raw_date[:10])
        else:
            event_date = raw_date

        details: dict = dict(raw.get("details") or {})
        metadata = raw.get("metadata") or {}
        if metadata:
            details["source_metadata"] = metadata

        return EventDto(
            symbol=str(raw["ticker"]),
            event_type=str(raw["type"]),
            event_date=event_date,
            title=str(raw.get("title") or f"{raw['type'].title()} - {raw['ticker']}"),
            details=details,
        )

    async def fetch_events(self, symbols: list[str], days_ahead: int = 30) -> list[EventDto]:
        """Fetch and normalise upcoming events from Provider A.

        Transparently handles the provider's known failure modes:

        * **Rate limiting** — on :class:`~providers.provider_a.RateLimitError`,
          sleeps for ``retry_after`` seconds then retries.
        * **Transient unavailability** — on
          :class:`~providers.provider_a.ProviderUnavailableError`,
          retries with exponential back-off (``2 ** attempt`` seconds).
        * **In-response duplicates** — Provider A occasionally returns the
          same ``event_id`` twice (~15 % of responses); duplicates are
          silently dropped.

        Args:
            symbols: Ticker symbols to query (e.g. ``["AAPL", "MSFT"]``).
            days_ahead: How many calendar days into the future to look.
                Defaults to ``30``.

        Returns:
            De-duplicated list of :class:`~app.core.dto.EventDto` instances
            for all requested symbols.  Returns an empty list if the provider
            returns no events.

        Raises:
            RateLimitError: If the rate limit is still exceeded after
                ``max_retries`` attempts.
            ProviderUnavailableError: If the provider remains unavailable
                after ``max_retries`` attempts.
        """
        seen_ids: set[str] = set()
        events: list[EventDto] = []

        async with ProviderA(api_key=self._api_key) as provider:
            for attempt in range(self._max_retries):
                try:
                    raw_events = await provider.fetch_events(symbols, days_ahead=days_ahead)
                    for raw in raw_events:
                        event_id = str(raw.get("event_id") or "")
                        if event_id and event_id in seen_ids:
                            self._logger.debug("Provider A: skipping duplicate event_id=%s", event_id)
                            continue
                        if event_id:
                            seen_ids.add(event_id)
                        events.append(self._normalize(raw))
                    return events
                except RateLimitError as exc:
                    if attempt < self._max_retries - 1:
                        self._logger.warning("Provider A rate limit hit, sleeping %ss", exc.retry_after)
                        await asyncio.sleep(exc.retry_after)
                    else:
                        raise
                except ProviderUnavailableError:
                    if attempt < self._max_retries - 1:
                        backoff = 2 ** attempt
                        self._logger.warning("Provider A unavailable, retrying in %ss", backoff)
                        await asyncio.sleep(backoff)
                    else:
                        raise

        return events
