import asyncio
import logging

from app.core.dto import EventDto
from providers.provider_b import ProviderB, ProviderTimeoutError, RateLimitError
from datetime import datetime

EVENT_TYPE_MAP_B: dict[str, str] = {
    "earnings_release": "earnings",
    "dividend_payment": "dividend",
    "stock_split": "split",
    "economic_indicator": "economic",
}
"""Mapping from Provider B's ``event.category`` values to the unified event-type vocabulary."""


class ProviderBService:
    """Adapter that fetches and normalises events from Provider B.

    Provider B uses a nested JSON format and returns paginated responses.
    This service flattens the structure into the unified
    :class:`~app.core.dto.EventDto` schema, handles pagination, and
    recovers from the provider's known transient failures.

    Args:
        api_key: Authentication credential for the Provider B API.
        max_retries: Maximum number of per-page retry attempts before
            propagating an unrecoverable error to the caller.
        max_pages: Upper bound on pagination depth.  Acts as a safety
            valve against runaway pagination loops.
    """

    def __init__(self, api_key: str, max_retries: int, max_pages: int) -> None:
        self._logger = logging.getLogger(__name__)
        self._api_key = api_key
        self._max_retries = max_retries
        self._max_pages = max_pages

    def _normalize(self, raw: dict) -> EventDto | None:
        """Convert a single Provider B raw event dict into an :class:`~app.core.dto.EventDto`.

        Provider B field mapping:

        +----------------------------------+------------------------------+
        | Provider B key                   | EventDto field               |
        +==================================+==============================+
        | ``instrument.symbol``            | ``symbol``                   |
        | ``event.category``               | ``event_type`` (remapped)    |
        | ``event.scheduled_at``           | ``event_date``               |
        | ``event.title``                  | ``title``                    |
        | ``event.description``            | ``details.description``      |
        | ``event.{earnings,dividend,      | ``details`` (merged)         |
        |   economic}_data``               |                              |
        | ``provider_metadata``            | ``details.source_metadata``  |
        +----------------------------------+------------------------------+

        The ``event.category`` value is translated via :data:`EVENT_TYPE_MAP_B`;
        unknown categories are passed through unchanged.

        Args:
            raw: A single raw event dict as returned by ``ProviderB.fetch_events``.

        Returns:
            A normalised :class:`~app.core.dto.EventDto`, or ``None`` if
            the record is malformed (missing or ``None`` ``instrument`` /
            ``event`` blocks).  Malformed records are logged at ``WARNING``
            level and skipped by the caller.
        """
        instrument = raw.get("instrument") or {}
        event_block = raw.get("event") or {}
        if not instrument or not event_block:
            self._logger.warning("Provider B: skipping malformed record id=%s", raw.get("id"))
            return None

        symbol = str(instrument["symbol"])
        raw_type = str(event_block["category"])
        event_type = EVENT_TYPE_MAP_B.get(raw_type, raw_type)

        scheduled_at = event_block["scheduled_at"]
        if isinstance(scheduled_at, str):
            # Python <3.11 fromisoformat doesn't handle the "Z" UTC suffix
            normalized = scheduled_at.replace("Z", "+00:00")
            event_date = datetime.fromisoformat(normalized).date()
        elif isinstance(scheduled_at, datetime):
            event_date = scheduled_at.date()
        else:
            event_date = scheduled_at

        details: dict = {}
        if description := event_block.get("description"):
            details["description"] = description

        # Merge type-specific data blocks
        for data_key in ("earnings_data", "dividend_data", "economic_data"):
            if data_block := event_block.get(data_key):
                details.update(data_block)

        if provider_meta := raw.get("provider_metadata"):
            details["source_metadata"] = provider_meta

        title = str(event_block.get("title") or f"{event_type.title()} - {symbol}")

        return EventDto(
            symbol=symbol,
            event_type=event_type,
            event_date=event_date,
            title=title,
            details=details,
        )

    async def fetch_events(self, symbols: list[str], days_ahead: int = 30) -> list[EventDto]:
        """Fetch and normalise upcoming events from Provider B, following pagination.

        Transparently handles the provider's known failure modes:

        * **Rate limiting** — on :class:`~providers.provider_b.RateLimitError`,
          sleeps for ``retry_after`` seconds then retries the current page.
        * **Timeouts** — on :class:`~providers.provider_b.ProviderTimeoutError`,
          retries the current page with exponential back-off
          (``2 ** attempt`` seconds).
        * **Stuck pagination** — if the same ``event.id`` reappears on a
          subsequent page (~10 % of sessions), pagination is aborted early
          to prevent an infinite loop.
        * **Malformed records** — records missing ``instrument`` or ``event``
          blocks are skipped via :meth:`_normalize` returning ``None``.

        Args:
            symbols: Ticker symbols to query (e.g. ``["AAPL", "MSFT"]``).
            days_ahead: How many calendar days into the future to look.
                Defaults to ``30``.

        Returns:
            Flat list of :class:`~app.core.dto.EventDto` instances collected
            across all pages for all requested symbols.  Returns an empty
            list if the provider returns no events or all records are
            malformed.

        Raises:
            RateLimitError: If the rate limit is still exceeded after
                ``max_retries`` attempts on the same page.
            ProviderTimeoutError: If the provider keeps timing out after
                ``max_retries`` attempts on the same page.
        """
        events: list[EventDto] = []
        seen_ids: set[str] = set()
        cursor: str | None = None

        async with ProviderB(api_key=self._api_key) as provider:
            for page_num in range(self._max_pages):
                result: dict | None = None

                for attempt in range(self._max_retries):
                    try:
                        result = await provider.fetch_events(
                            symbols, days_ahead=days_ahead, cursor=cursor
                        )
                        break
                    except RateLimitError as exc:
                        if attempt < self._max_retries - 1:
                            self._logger.warning(
                                "Provider B rate limit hit, sleeping %ss", exc.retry_after
                            )
                            await asyncio.sleep(exc.retry_after)
                        else:
                            raise
                    except ProviderTimeoutError:
                        if attempt < self._max_retries - 1:
                            backoff = 2 ** attempt
                            self._logger.warning("Provider B timeout, retrying in %ss", backoff)
                            await asyncio.sleep(backoff)
                        else:
                            raise

                if result is None:
                    break

                page_events: list[dict] = result.get("events") or []
                stuck = False
                for raw in page_events:
                    event_id = str(raw.get("id") or "")
                    if event_id and event_id in seen_ids:
                        self._logger.warning(
                            "Provider B: pagination stuck at page %d, aborting", page_num
                        )
                        stuck = True
                        break
                    if event_id:
                        seen_ids.add(event_id)
                    normalized = self._normalize(raw)
                    if normalized is not None:
                        events.append(normalized)

                if stuck:
                    break

                pagination: dict = result.get("pagination") or {}
                if not pagination.get("has_next"):
                    break

                new_cursor: str | None = pagination.get("next_cursor")
                if new_cursor is None or new_cursor == cursor:
                    self._logger.warning("Provider B: cursor unchanged, stopping pagination")
                    break
                cursor = new_cursor

        return events
