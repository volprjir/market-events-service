import pytest

from app.services.health_service import HealthService



@pytest.fixture
def service(mock_cache, mock_session):
    return HealthService(mock_cache, mock_session)


class TestHealthService:
    async def test_all_ok(self, service):
        result = await service.check()
        assert result.status == "ok"
        assert result.redis == "ok"
        assert result.db == "ok"

    async def test_redis_error_returns_degraded(self, service, mock_cache):
        mock_cache.size.side_effect = RuntimeError("Redis down")
        result = await service.check()
        assert result.redis == "error"
        assert result.status == "degraded"

    async def test_db_error_returns_degraded(self, service, mock_session):
        mock_session.execute.side_effect = RuntimeError("DB down")
        result = await service.check()
        assert result.db == "error"
        assert result.status == "degraded"

    async def test_both_errors_returns_degraded(self, service, mock_cache, mock_session):
        mock_cache.size.side_effect = RuntimeError("Redis down")
        mock_session.execute.side_effect = RuntimeError("DB down")
        result = await service.check()
        assert result.redis == "error"
        assert result.db == "error"
        assert result.status == "degraded"

    async def test_redis_error_does_not_prevent_db_check(self, service, mock_cache, mock_session):
        mock_cache.size.side_effect = RuntimeError("Redis down")
        result = await service.check()
        mock_session.execute.assert_awaited_once()

    async def test_db_error_does_not_prevent_redis_check(self, service, mock_cache, mock_session):
        mock_session.execute.side_effect = RuntimeError("DB down")
        result = await service.check()
        mock_cache.size.assert_awaited_once()
