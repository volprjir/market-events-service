from datetime import date
from unittest.mock import AsyncMock, patch

import pytest

from app.core.dto import EventDto
from app.services.provider_a_service import ProviderAService
from providers.provider_a import ProviderUnavailableError, RateLimitError


# Local fixtures

@pytest.fixture
def make_raw():
    """Factory that produces a minimal Provider-A raw event dict."""

    def _factory(
        event_id: str = "evt-1",
        ticker: str = "AAPL",
        event_type: str = "earnings",
        date_str: str = "2026-04-10",
        title: str | None = None,
        details: dict | None = None,
        metadata: dict | None = None,
    ) -> dict:
        raw: dict = {
            "event_id": event_id,
            "ticker": ticker,
            "type": event_type,
            "date": date_str,
            "title": title or f"{ticker} {event_type}",
        }
        if details is not None:
            raw["details"] = details
        if metadata is not None:
            raw["metadata"] = metadata
        return raw

    return _factory


@pytest.fixture
def patched_provider_a(make_async_cm):
    """Patches ProviderA import; yields the inner AsyncMock client instance."""
    instance = AsyncMock()
    cm = make_async_cm(instance)
    with patch("app.services.provider_a_service.ProviderA", return_value=cm):
        yield instance


class TestNormalize:
    def test_basic_fields(self, provider_a_service, make_raw):
        dto = provider_a_service._normalize(make_raw())
        assert dto.symbol == "AAPL"
        assert dto.event_type == "earnings"
        assert dto.event_date == date(2026, 4, 10)

    def test_symbol_uppercased_via_validator(self, provider_a_service, make_raw):
        dto = provider_a_service._normalize(make_raw(ticker="aapl"))
        assert dto.symbol == "AAPL"

    def test_details_merged_with_metadata(self, provider_a_service, make_raw):
        dto = provider_a_service._normalize(
            make_raw(details={"amount": 0.75}, metadata={"source": "pa"})
        )
        assert dto.details["amount"] == 0.75
        assert dto.details["source_metadata"] == {"source": "pa"}

    def test_no_metadata_key_absent_from_details(self, provider_a_service, make_raw):
        dto = provider_a_service._normalize(make_raw(details={"amount": 0.75}))
        assert "source_metadata" not in dto.details

    def test_generates_title_when_absent(self, provider_a_service, make_raw):
        raw = make_raw()
        raw.pop("title")
        dto = provider_a_service._normalize(raw)
        assert "AAPL" in dto.title

    def test_date_as_date_object_passthrough(self, provider_a_service, make_raw):
        raw = make_raw()
        raw["date"] = date(2026, 6, 1)
        dto = provider_a_service._normalize(raw)
        assert dto.event_date == date(2026, 6, 1)


class TestFetchEvents:
    async def test_returns_normalised_event_dtos(
        self, provider_a_service, patched_provider_a, make_raw
    ):
        patched_provider_a.fetch_events.return_value = [
            make_raw("e1", ticker="AAPL"),
            make_raw("e2", ticker="MSFT"),
        ]
        result = await provider_a_service.fetch_events(["AAPL", "MSFT"])
        assert len(result) == 2
        assert all(isinstance(e, EventDto) for e in result)

    async def test_deduplicates_repeated_event_id_within_one_response(
        self, provider_a_service, patched_provider_a, make_raw
    ):
        raw = make_raw("dup-id")
        patched_provider_a.fetch_events.return_value = [raw, raw]
        result = await provider_a_service.fetch_events(["AAPL"])
        assert len(result) == 1

    async def test_events_without_id_are_all_kept(
        self, provider_a_service, patched_provider_a, make_raw
    ):
        patched_provider_a.fetch_events.return_value = [
            make_raw(event_id="", ticker="AAPL"),
            make_raw(event_id="", ticker="MSFT"),
        ]
        result = await provider_a_service.fetch_events(["AAPL", "MSFT"])
        assert len(result) == 2

    @pytest.mark.parametrize("error,expected_sleep", [
        (RateLimitError(retry_after=5), 5),
        (ProviderUnavailableError("5xx"), 1),  # backoff: 2**0 = 1
    ])
    async def test_retries_on_transient_error_then_succeeds(
        self, provider_a_service, patched_provider_a, make_raw, error, expected_sleep
    ):
        patched_provider_a.fetch_events.side_effect = [error, [make_raw()]]
        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            result = await provider_a_service.fetch_events(["AAPL"])
        assert len(result) == 1
        mock_sleep.assert_called_once_with(expected_sleep)

    @pytest.mark.parametrize("error", [
        RateLimitError(retry_after=1),
        ProviderUnavailableError("down"),
    ])
    async def test_raises_after_max_retries_exhausted(
        self, patched_provider_a, make_async_cm, error
    ):
        svc = ProviderAService(api_key="test-key", max_retries=2)
        patched_provider_a.fetch_events.side_effect = error
        with patch("asyncio.sleep", new_callable=AsyncMock), pytest.raises(type(error)):
            await svc.fetch_events(["AAPL"])
