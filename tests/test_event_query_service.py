from unittest.mock import AsyncMock

import pytest

from app.services.event_query_service import EventQueryService


@pytest.fixture
def service(mock_repo, mock_cache) -> EventQueryService:
    return EventQueryService(mock_repo, mock_cache)


class TestListEvents:
    async def test_list_events_cache_hit(self, service, mock_cache, mock_repo, event):
        mock_cache.get = AsyncMock(
            return_value={
                "data": [event.model_dump(mode="json")],
                "total": 1,
            }
        )

        result = await service.list_events(symbols=["AAPL"])

        assert result.cache_hit is True
        assert result.total == 1
        assert len(result.data) == 1
        assert result.data[0].symbol == "AAPL"
        mock_repo.list_events.assert_not_called()

    async def test_list_events_cache_miss(self, service, mock_cache, mock_repo, event):
        mock_cache.get = AsyncMock(return_value=None)
        mock_repo.list_events = AsyncMock(return_value=([event], 1))

        result = await service.list_events(symbols=["AAPL"])

        assert result.cache_hit is False
        assert result.total == 1
        assert len(result.data) == 1
        mock_repo.list_events.assert_called_once()
        mock_cache.set.assert_called_once()

    async def test_list_events_cache_error_falls_back_to_db(self, service, mock_cache, mock_repo, event, caplog):
        mock_cache.get = AsyncMock(side_effect=RuntimeError("redis down"))
        mock_repo.list_events = AsyncMock(return_value=([event], 1))

        import logging

        with caplog.at_level(logging.WARNING):
            result = await service.list_events(symbols=["AAPL"])

        assert result.cache_hit is False
        assert len(result.data) == 1
        mock_repo.list_events.assert_called_once()
        assert any("cache get failed" in record.message for record in caplog.records)


class TestGetEventById:
    async def test_cache_hit(self, service, mock_cache, mock_repo, event, event_id):
        mock_cache.get = AsyncMock(return_value=event.model_dump(mode="json"))

        result = await service.get_event_by_id(event_id)

        assert result.cache_hit is True
        assert result.data is not None
        assert result.data.id == event_id
        mock_repo.get_event_by_id.assert_not_called()

    async def test_cache_miss_found(self, service, mock_cache, mock_repo, event, event_id):
        mock_cache.get = AsyncMock(return_value=None)
        mock_repo.get_event_by_id = AsyncMock(return_value=event)

        result = await service.get_event_by_id(event_id)

        assert result.cache_hit is False
        assert result.data is not None
        assert result.data.symbol == "AAPL"
        mock_repo.get_event_by_id.assert_called_once_with(event_id)
        mock_cache.set.assert_called_once()

    async def test_cache_miss_not_found(self, service, mock_cache, mock_repo, event, event_id):
        mock_cache.get = AsyncMock(return_value=None)
        mock_repo.get_event_by_id = AsyncMock(return_value=None)

        result = await service.get_event_by_id(event_id)

        assert result.cache_hit is False
        assert result.data is None
        mock_cache.set.assert_not_called()

    async def test_cache_error_falls_back_to_db(self, service, mock_cache, mock_repo, event, caplog, event_id):
        mock_cache.get = AsyncMock(side_effect=RuntimeError("redis down"))
        mock_repo.get_event_by_id = AsyncMock(return_value=event)

        import logging

        with caplog.at_level(logging.WARNING):
            result = await service.get_event_by_id(event_id)

        assert result.cache_hit is False
        assert result.data is not None
        mock_repo.get_event_by_id.assert_called_once_with(event_id)
        assert any("cache get failed" in record.message for record in caplog.records)
