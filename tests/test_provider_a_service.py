from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.dto import EventDto
from app.services.provider_a_service import ProviderAService
from providers.provider_a import ProviderUnavailableError, RateLimitError

# Local fixtures


@pytest.fixture
def raw_event() -> dict:
    return {"event_id": "evt-1", "ticker": "AAPL", "type": "earnings", "date": "2026-04-10", "title": "AAPL earnings"}


@pytest.fixture
def raw_msft_event() -> dict:
    return {"event_id": "evt-2", "ticker": "MSFT", "type": "earnings", "date": "2026-04-10", "title": "MSFT earnings"}


@pytest.fixture
def raw_event_no_id() -> dict:
    return {"event_id": "", "ticker": "AAPL", "type": "earnings", "date": "2026-04-10", "title": "AAPL earnings"}


@pytest.fixture
def raw_msft_event_no_id() -> dict:
    return {"event_id": "", "ticker": "MSFT", "type": "earnings", "date": "2026-04-10", "title": "MSFT earnings"}


@pytest.fixture
def patched_provider_a():
    """Patches ProviderA import; yields the inner AsyncMock client instance."""
    instance = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=instance)
    cm.__aexit__ = AsyncMock(return_value=False)
    with patch("app.services.provider_a_service.ProviderA", return_value=cm):
        yield instance


class TestNormalize:
    def test_basic_fields(self, provider_a_service, raw_event):
        dto = provider_a_service._normalize(raw_event)
        assert dto.symbol == "AAPL"
        assert dto.event_type == "earnings"
        assert dto.event_date == date(2026, 4, 10)

    def test_symbol_uppercased_via_validator(self, provider_a_service, raw_event):
        raw_event["ticker"] = "aapl"
        dto = provider_a_service._normalize(raw_event)
        assert dto.symbol == "AAPL"

    def test_details_merged_with_metadata(self, provider_a_service, raw_event):
        raw_event["details"] = {"amount": 0.75}
        raw_event["metadata"] = {"source": "pa"}
        dto = provider_a_service._normalize(raw_event)
        assert dto.details["amount"] == 0.75
        assert dto.details["source_metadata"] == {"source": "pa"}

    def test_no_metadata_key_absent_from_details(self, provider_a_service, raw_event):
        raw_event["details"] = {"amount": 0.75}
        dto = provider_a_service._normalize(raw_event)
        assert "source_metadata" not in dto.details

    def test_generates_title_when_absent(self, provider_a_service, raw_event):
        del raw_event["title"]
        dto = provider_a_service._normalize(raw_event)
        assert "AAPL" in dto.title

    def test_date_as_date_object_passthrough(self, provider_a_service, raw_event):
        raw_event["date"] = date(2026, 6, 1)
        dto = provider_a_service._normalize(raw_event)
        assert dto.event_date == date(2026, 6, 1)


class TestFetchEvents:
    async def test_returns_normalised_event_dtos(
        self, provider_a_service, patched_provider_a, raw_event, raw_msft_event
    ):
        patched_provider_a.fetch_events.return_value = [raw_event, raw_msft_event]
        result = await provider_a_service.fetch_events(["AAPL", "MSFT"])
        assert len(result) == 2
        assert all(isinstance(e, EventDto) for e in result)

    async def test_deduplicates_repeated_event_id_within_one_response(
        self, provider_a_service, patched_provider_a, raw_event
    ):
        patched_provider_a.fetch_events.return_value = [raw_event, raw_event]
        result = await provider_a_service.fetch_events(["AAPL"])
        assert len(result) == 1

    async def test_events_without_id_are_all_kept(
        self, provider_a_service, patched_provider_a, raw_event_no_id, raw_msft_event_no_id
    ):
        patched_provider_a.fetch_events.return_value = [raw_event_no_id, raw_msft_event_no_id]
        result = await provider_a_service.fetch_events(["AAPL", "MSFT"])
        assert len(result) == 2

    @pytest.mark.parametrize(
        "error,expected_sleep",
        [
            (RateLimitError(retry_after=5), 5),
            (ProviderUnavailableError("5xx"), 1),  # backoff: 2**0 = 1
        ],
    )
    async def test_retries_on_transient_error_then_succeeds(
        self, provider_a_service, patched_provider_a, raw_event, error, expected_sleep
    ):
        patched_provider_a.fetch_events.side_effect = [error, [raw_event]]
        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            result = await provider_a_service.fetch_events(["AAPL"])
        assert len(result) == 1
        mock_sleep.assert_called_once_with(expected_sleep)

    @pytest.mark.parametrize(
        "error",
        [
            RateLimitError(retry_after=1),
            ProviderUnavailableError("down"),
        ],
    )
    async def test_raises_after_max_retries_exhausted(self, patched_provider_a, error):
        svc = ProviderAService(api_key="test-key", max_retries=2)
        patched_provider_a.fetch_events.side_effect = error
        with patch("asyncio.sleep", new_callable=AsyncMock), pytest.raises(type(error)):
            await svc.fetch_events(["AAPL"])
