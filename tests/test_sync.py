import time
from unittest.mock import AsyncMock

import pytest

from app.core.cache_keys import CacheKeys
from app.core.dto import ProviderFetchResultsDto
from app.services.sync_service import SyncService


@pytest.fixture
def mock_cache():
    return AsyncMock()


@pytest.fixture
def mock_repo():
    repo = AsyncMock()
    repo.upsert_events.return_value = (3, 1)
    return repo


@pytest.fixture
def mock_market_data(event):
    svc = AsyncMock()
    svc.fetch_data.return_value = ProviderFetchResultsDto(status="completed", errors=[], data=[event])
    return svc


@pytest.fixture
def service(mock_market_data, mock_repo, mock_cache):
    return SyncService(mock_market_data, mock_repo, mock_cache, sync_cooldown_seconds=3600)


class TestSync:
    async def test_force_true_bypasses_cache_check(self, service, mock_cache):
        await service.sync(["AAPL"], force=True)
        mock_cache.get.assert_not_called()

    async def test_force_false_skips_symbol_within_cooldown(self, service, mock_cache, mock_market_data):
        mock_cache.get.return_value = str(time.time())
        result = await service.sync(["AAPL"], force=False)
        assert "AAPL" in result.symbols_skipped
        mock_market_data.fetch_data.assert_not_called()

    async def test_force_false_syncs_symbol_past_cooldown(self, service, mock_cache, mock_market_data):
        mock_cache.get.return_value = str(time.time() - 7200)
        result = await service.sync(["AAPL"], force=False)
        assert "AAPL" in result.symbols_synced
        mock_market_data.fetch_data.assert_awaited_once()

    async def test_all_symbols_skipped_returns_early(self, service, mock_cache, mock_repo, mock_market_data):
        mock_cache.get.return_value = str(time.time())
        result = await service.sync(["AAPL", "MSFT"], force=False)
        assert result.symbols_synced == []
        mock_market_data.fetch_data.assert_not_called()
        mock_repo.upsert_events.assert_not_called()

    async def test_cache_set_called_per_symbol_after_sync(self, service, mock_cache):
        await service.sync(["AAPL", "MSFT"], force=True)
        keys_used = [call.args[0] for call in mock_cache.set.call_args_list]
        assert CacheKeys.sync_last("AAPL") in keys_used
        assert CacheKeys.sync_last("MSFT") in keys_used

    async def test_query_cache_invalidated_after_sync(self, service, mock_cache):
        await service.sync(["AAPL"], force=True)
        mock_cache.delete_pattern.assert_awaited_once_with(CacheKeys.events_query_pattern())

    async def test_cache_get_error_proceeds_with_sync(self, service, mock_cache, mock_market_data):
        mock_cache.get.side_effect = RuntimeError("Redis down")
        result = await service.sync(["AAPL"], force=False)
        assert "AAPL" in result.symbols_synced
        mock_market_data.fetch_data.assert_awaited_once()

    async def test_cache_set_error_does_not_raise(self, service, mock_cache):
        mock_cache.set.side_effect = RuntimeError("Redis down")
        await service.sync(["AAPL"], force=True)

    async def test_cache_invalidation_error_does_not_raise(self, service, mock_cache):
        mock_cache.delete_pattern.side_effect = RuntimeError("Redis down")
        await service.sync(["AAPL"], force=True)

    async def test_result_dto_fields(self, service, mock_cache, mock_repo, mock_market_data):
        result = await service.sync(["AAPL"], force=True)
        assert result.symbols_synced == ["AAPL"]
        assert result.symbols_skipped == []
        assert result.events_created == 3
        assert result.events_updated == 1
        assert result.status == "completed"
