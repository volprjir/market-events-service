from datetime import date, datetime
from unittest.mock import AsyncMock, patch

import pytest

from app.core.dto import EventDto
from app.services.provider_b_service import ProviderBService
from providers.provider_b import ProviderTimeoutError, RateLimitError


# Local fixtures

@pytest.fixture
def make_raw():
    """Factory that produces a minimal Provider-B raw event dict."""

    def _factory(
        id: str = "pb-1",
        symbol: str = "AAPL",
        category: str = "earnings_release",
        scheduled_at: str = "2026-04-10T09:00:00Z",
        title: str | None = None,
        extra_event_fields: dict | None = None,
        provider_metadata: dict | None = None,
    ) -> dict:
        event_block: dict = {
            "category": category,
            "scheduled_at": scheduled_at,
            "title": title or f"{symbol} event",
        }
        if extra_event_fields:
            event_block.update(extra_event_fields)
        raw: dict = {
            "id": id,
            "instrument": {"symbol": symbol, "exchange": "NASDAQ"},
            "event": event_block,
        }
        if provider_metadata is not None:
            raw["provider_metadata"] = provider_metadata
        return raw

    return _factory


@pytest.fixture
def patched_provider_b(make_async_cm):
    """Patches ProviderB import; yields the inner AsyncMock client instance."""
    instance = AsyncMock()
    cm = make_async_cm(instance)
    with patch("app.services.provider_b_service.ProviderB", return_value=cm):
        yield instance


def make_page(events: list, *, has_next: bool = False, next_cursor: str | None = None) -> dict:
    return {"events": events, "pagination": {"has_next": has_next, "next_cursor": next_cursor}}


class TestNormalize:
    @pytest.mark.parametrize("raw_category,expected_type", [
        ("earnings_release", "earnings"),
        ("dividend_payment", "dividend"),
        ("stock_split", "split"),
        ("economic_indicator", "economic"),
    ])
    def test_maps_known_event_types(self, provider_b_service, make_raw, raw_category, expected_type):
        dto = provider_b_service._normalize(make_raw(category=raw_category))
        assert dto.event_type == expected_type

    def test_unknown_event_type_passed_through(self, provider_b_service, make_raw):
        dto = provider_b_service._normalize(make_raw(category="custom_type"))
        assert dto.event_type == "custom_type"

    @pytest.mark.parametrize("scheduled_at,expected_date", [
        ("2026-04-10T14:30:00Z", date(2026, 4, 10)),
        ("2026-04-10T14:30:00+00:00", date(2026, 4, 10)),
        (datetime(2026, 4, 10, 9, 0, 0), date(2026, 4, 10)),
    ])
    def test_parses_scheduled_at_formats(
        self, provider_b_service, make_raw, scheduled_at, expected_date
    ):
        raw = make_raw()
        raw["event"]["scheduled_at"] = scheduled_at
        dto = provider_b_service._normalize(raw)
        assert dto.event_date == expected_date

    @pytest.mark.parametrize("raw", [
        {"id": "x", "event": {"category": "earnings_release", "scheduled_at": "2026-04-10T09:00:00Z"}},
        {"id": "x", "instrument": None, "event": {"category": "c", "scheduled_at": "2026-04-10T09:00:00Z"}},
        {"id": "x", "instrument": {"symbol": "AAPL"}},
        {"id": "x", "instrument": {"symbol": "AAPL"}, "event": None},
    ])
    def test_malformed_record_returns_none(self, provider_b_service, raw):
        assert provider_b_service._normalize(raw) is None

    @pytest.mark.parametrize("data_key,payload,expected_field", [
        ("earnings_data", {"eps_consensus": 2.5}, "eps_consensus"),
        ("dividend_data", {"amount_per_share": 0.88}, "amount_per_share"),
        ("economic_data", {"indicator_name": "CPI"}, "indicator_name"),
    ])
    def test_merges_type_specific_data_blocks(
        self, provider_b_service, make_raw, data_key, payload, expected_field
    ):
        dto = provider_b_service._normalize(make_raw(extra_event_fields={data_key: payload}))
        assert dto.details[expected_field] == payload[expected_field]

    def test_description_included_in_details(self, provider_b_service, make_raw):
        raw = make_raw(extra_event_fields={"description": "Quarterly call"})
        assert provider_b_service._normalize(raw).details["description"] == "Quarterly call"

    def test_provider_metadata_stored_under_source_metadata(self, provider_b_service, make_raw):
        raw = make_raw(provider_metadata={"quality_score": 95})
        assert provider_b_service._normalize(raw).details["source_metadata"] == {"quality_score": 95}

    def test_returns_event_dto(self, provider_b_service, make_raw):
        assert isinstance(provider_b_service._normalize(make_raw()), EventDto)


class TestFetchEvents:
    async def test_single_page_returns_normalised_events(
        self, provider_b_service, patched_provider_b, make_raw
    ):
        patched_provider_b.fetch_events.return_value = make_page([make_raw()])
        result = await provider_b_service.fetch_events(["AAPL"])
        assert len(result) == 1
        assert isinstance(result[0], EventDto)

    async def test_malformed_records_are_skipped(
        self, provider_b_service, patched_provider_b, make_raw
    ):
        bad = {"id": "bad", "instrument": None, "event": None}
        patched_provider_b.fetch_events.return_value = make_page([make_raw(), bad])
        result = await provider_b_service.fetch_events(["AAPL"])
        assert len(result) == 1

    async def test_follows_pagination_across_pages(
        self, provider_b_service, patched_provider_b, make_raw
    ):
        patched_provider_b.fetch_events.side_effect = [
            make_page([make_raw("pb-1", symbol="AAPL")], has_next=True, next_cursor="cur1"),
            make_page([make_raw("pb-2", symbol="MSFT")]),
        ]
        result = await provider_b_service.fetch_events(["AAPL", "MSFT"])
        assert len(result) == 2

    async def test_stops_when_no_more_pages(
        self, provider_b_service, patched_provider_b, make_raw
    ):
        patched_provider_b.fetch_events.return_value = make_page([make_raw()])
        await provider_b_service.fetch_events(["AAPL"])
        assert patched_provider_b.fetch_events.call_count == 1

    async def test_aborts_on_stuck_pagination(
        self, provider_b_service, patched_provider_b, make_raw
    ):
        event = make_raw("stuck-id")
        patched_provider_b.fetch_events.side_effect = [
            make_page([event], has_next=True, next_cursor="cur1"),
            make_page([event], has_next=True, next_cursor="cur2"),  # same id → stuck
        ]
        result = await provider_b_service.fetch_events(["AAPL"])
        assert len(result) == 1  # second occurrence discarded

    @pytest.mark.parametrize("error,expected_sleep", [
        (RateLimitError(retry_after=5), 5),
        (ProviderTimeoutError("timeout"), 1),  # backoff: 2**0 = 1
    ])
    async def test_retries_on_transient_error_then_succeeds(
        self, provider_b_service, patched_provider_b, make_raw, error, expected_sleep
    ):
        patched_provider_b.fetch_events.side_effect = [error, make_page([make_raw()])]
        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            result = await provider_b_service.fetch_events(["AAPL"])
        assert len(result) == 1
        mock_sleep.assert_called_once_with(expected_sleep)

    @pytest.mark.parametrize("error", [
        RateLimitError(retry_after=1),
        ProviderTimeoutError("timeout"),
    ])
    async def test_raises_after_max_retries_exhausted(
        self, patched_provider_b, error
    ):
        svc = ProviderBService(api_key="test-key", max_retries=2, max_pages=5)
        patched_provider_b.fetch_events.side_effect = error
        with patch("asyncio.sleep", new_callable=AsyncMock), pytest.raises(type(error)):
            await svc.fetch_events(["AAPL"])
