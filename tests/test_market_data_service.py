from datetime import date
from unittest.mock import AsyncMock

import pytest

from app.core.dto import EventDto
from app.services.market_data_service import MarketDataService

# Local fixtures


@pytest.fixture
def provider_a_mock(event) -> AsyncMock:
    p = AsyncMock()
    p.fetch_events = AsyncMock(return_value=[event])
    return p


@pytest.fixture
def provider_b_mock() -> AsyncMock:
    msft = EventDto(symbol="MSFT", event_type="dividend", event_date=date(2026, 4, 1), title="Test event", details={})
    p = AsyncMock()
    p.fetch_events = AsyncMock(return_value=[msft])
    return p


@pytest.fixture
def market_data_service(provider_a_mock, provider_b_mock) -> MarketDataService:
    return MarketDataService(provider_a_mock, provider_b_mock)


@pytest.fixture
def failing_service() -> MarketDataService:
    pa = AsyncMock()
    pa.fetch_events = AsyncMock(side_effect=RuntimeError("provider down"))
    pb = AsyncMock()
    pb.fetch_events = AsyncMock(side_effect=RuntimeError("provider down"))
    return MarketDataService(pa, pb)


class TestDeduplicate:
    @pytest.mark.parametrize(
        "a_events,b_events,expected_count",
        [
            (["AAPL/earnings"], ["MSFT/dividend"], 2),  # no overlap
            (["AAPL/earnings"], ["AAPL/earnings"], 1),  # full overlap → one result
            ([], ["AAPL/split"], 1),  # B-only
            (["AAPL/earnings"], [], 1),  # A-only
            ([], [], 0),  # both empty
        ],
    )
    def test_output_count(self, market_data_service, a_events, b_events, expected_count):
        def parse(spec: str) -> EventDto:
            symbol, event_type = spec.split("/")
            return EventDto(
                symbol=symbol, event_type=event_type, event_date=date(2026, 4, 1), title="Test event", details={}
            )

        result = market_data_service.deduplicate(
            [parse(s) for s in a_events],
            [parse(s) for s in b_events],
        )
        assert len(result) == expected_count

    def test_provider_a_details_take_precedence_on_overlap(self, market_data_service):
        a = EventDto(
            symbol="AAPL",
            event_type="earnings",
            event_date=date(2026, 4, 1),
            title="Test event",
            details={"eps": 2.0, "a_only": True},
        )
        b = EventDto(
            symbol="AAPL",
            event_type="earnings",
            event_date=date(2026, 4, 1),
            title="Test event",
            details={"eps": 1.0, "b_only": True},
        )
        (result,) = market_data_service.deduplicate([a], [b])
        assert result.details["eps"] == 2.0  # A wins on conflict
        assert result.details["a_only"] is True  # A's unique fields kept
        assert result.details["b_only"] is True  # B's unique fields merged in

    def test_different_dates_are_separate_events(self, market_data_service):
        a = EventDto(symbol="AAPL", event_type="earnings", event_date=date(2026, 4, 1), title="Test event", details={})
        b = EventDto(symbol="AAPL", event_type="earnings", event_date=date(2026, 7, 1), title="Test event", details={})
        assert len(market_data_service.deduplicate([a], [b])) == 2


class TestFetchData:
    async def test_merges_both_providers(self, market_data_service):
        result = await market_data_service.fetch_data(["AAPL", "MSFT"])
        assert len(result.data) == 2

    async def test_passes_symbols_and_days_ahead_to_both_providers(
        self, market_data_service, provider_a_mock, provider_b_mock
    ):
        await market_data_service.fetch_data(["AAPL", "MSFT"], days_ahead=14)
        provider_a_mock.fetch_events.assert_called_once_with(["AAPL", "MSFT"], 14)
        provider_b_mock.fetch_events.assert_called_once_with(["AAPL", "MSFT"], 14)

    @pytest.mark.parametrize(
        "fail_side,expected_symbol",
        [
            ("a", "MSFT"),
            ("b", "AAPL"),
        ],
    )
    async def test_single_provider_failure_returns_other_data(self, fail_side, expected_symbol):
        aapl = EventDto(
            symbol="AAPL", event_type="earnings", event_date=date(2026, 4, 1), title="Test event", details={}
        )
        msft = EventDto(
            symbol="MSFT", event_type="dividend", event_date=date(2026, 4, 1), title="Test event", details={}
        )
        pa, pb = AsyncMock(), AsyncMock()
        if fail_side == "a":
            pa.fetch_events = AsyncMock(side_effect=RuntimeError("down"))
            pb.fetch_events = AsyncMock(return_value=[msft])
        else:
            pa.fetch_events = AsyncMock(return_value=[aapl])
            pb.fetch_events = AsyncMock(side_effect=RuntimeError("down"))
        result = await MarketDataService(pa, pb).fetch_data(["AAPL", "MSFT"])
        assert len(result.data) == 1
        assert result.data[0].symbol == expected_symbol

    async def test_both_providers_always_called(self, market_data_service, provider_a_mock, provider_b_mock):
        """Even when one provider fails, the other must still be awaited."""
        provider_a_mock.fetch_events.side_effect = RuntimeError()
        await market_data_service.fetch_data(["AAPL"])
        provider_b_mock.fetch_events.assert_called_once()

    async def test_both_providers_fail_raises_runtime_error(self, failing_service):
        with pytest.raises(RuntimeError, match="All providers failed"):
            await failing_service.fetch_data(["AAPL"])

    async def test_deduplication_applied_to_merged_results(self):
        shared = EventDto(
            symbol="AAPL", event_type="earnings", event_date=date(2026, 4, 1), title="Test event", details={"eps": 2.0}
        )
        b_extra = EventDto(
            symbol="AAPL",
            event_type="earnings",
            event_date=date(2026, 4, 1),
            title="Test event",
            details={"extra": "from_b"},
        )
        pa = AsyncMock()
        pa.fetch_events = AsyncMock(return_value=[shared])
        pb = AsyncMock()
        pb.fetch_events = AsyncMock(return_value=[b_extra])
        result = await MarketDataService(pa, pb).fetch_data(["AAPL"])
        assert result.data[0].details["eps"] == 2.0
        assert result.data[0].details["extra"] == "from_b"
