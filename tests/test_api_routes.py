"""
API-layer tests for GET /api/v1/events, GET /api/v1/events/{id},
POST /api/v1/sync, and GET /api/v1/health.

A fresh FastAPI app is created per session with rate-limiting disabled
(no Redis needed). Service-layer dependencies are replaced with AsyncMocks
via FastAPI's dependency_overrides.
"""

import uuid
from datetime import date, datetime
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.dependencies import (
    get_event_query_service,
    get_health_service,
    get_sync_service,
)
from app.core.dto import (
    CacheResultDto,
    EventDto,
    EventListResultDto,
    HealthDto,
    SyncResultDto,
)
from app.core.enums import ComponentStatus, HealthStatus, SyncStatus
from app.main import create_app


@pytest.fixture(scope="session")
def test_app():
    test_settings = Settings(rate_limit_enabled=False)
    with (
        patch("app.core.middleware.get_settings", return_value=test_settings),
        patch("app.core.limiter.get_settings", return_value=test_settings),
        patch("app.main.get_settings", return_value=test_settings),
    ):
        return create_app()


@pytest.fixture
def client(test_app):
    return AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test")


@pytest.fixture
def mock_event_query_service():
    return AsyncMock()


@pytest.fixture
def mock_sync_service():
    return AsyncMock()


@pytest.fixture
def mock_health_service():
    return AsyncMock()


@pytest.fixture
def second_event():
    return EventDto(
        id=uuid.uuid4(),
        symbol="MSFT",
        event_type="earnings",
        event_date=date(2026, 4, 1),
        title="Second event",
        details={},
        created_at=datetime(2026, 3, 1, 12, 0, 0),
    )


@pytest.fixture
def two_events(event, second_event):
    return [event, second_event]


@pytest.fixture
def list_result_one(event):
    return EventListResultDto(data=[event], total=1, cache_hit=False)


@pytest.fixture
def list_result_one_cached(event):
    return EventListResultDto(data=[event], total=1, cache_hit=True)


@pytest.fixture
def list_result_empty():
    return EventListResultDto(data=[], total=0, cache_hit=False)


@pytest.fixture
def list_result_empty_cached():
    return EventListResultDto(data=[], total=0, cache_hit=True)


@pytest.fixture
def list_result_page_of_two_from_five(two_events):
    return EventListResultDto(data=two_events, total=5, cache_hit=False)


@pytest.fixture
def list_result_last_page(two_events):
    return EventListResultDto(data=two_events, total=4, cache_hit=False)


@pytest.fixture
def cache_result_hit(event):
    return CacheResultDto(data=event, cache_hit=True)


@pytest.fixture
def cache_result_miss(event):
    return CacheResultDto(data=event, cache_hit=False)


@pytest.fixture
def cache_result_not_found():
    return CacheResultDto(data=None, cache_hit=False)


@pytest.fixture
def sync_result():
    return SyncResultDto(
        status=SyncStatus.COMPLETED,
        symbols_synced=["AAPL"],
        symbols_skipped=[],
        events_created=5,
        events_updated=1,
        errors=[],
    )


@pytest.fixture
def partial_sync_result():
    return SyncResultDto(
        status=SyncStatus.PARTIAL,
        symbols_synced=["AAPL"],
        symbols_skipped=["MSFT"],
        events_created=3,
        events_updated=0,
        errors=["provider_b timeout"],
    )


@pytest.fixture
def healthy_dto():
    return HealthDto(
        status=HealthStatus.OK,
        redis=ComponentStatus.OK,
        db=ComponentStatus.OK,
    )


@pytest.fixture
def degraded_dto():
    return HealthDto(
        status=HealthStatus.DEGRADED,
        redis=ComponentStatus.ERROR,
        db=ComponentStatus.OK,
    )


class TestGetEvents:
    @pytest.fixture(autouse=True)
    def setup(self, test_app, mock_event_query_service):
        test_app.dependency_overrides[get_event_query_service] = lambda: mock_event_query_service
        yield
        test_app.dependency_overrides.clear()

    async def test_returns_envelope_with_defaults(self, client, mock_event_query_service, list_result_one):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_one)

        async with client as c:
            resp = await c.get("/api/v1/events")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["limit"] == 50
        assert body["offset"] == 0
        assert body["has_more"] is False
        assert len(body["data"]) == 1
        assert body["data"][0]["symbol"] == "AAPL"

    async def test_x_cache_miss_header(self, client, mock_event_query_service, list_result_empty):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_empty)

        async with client as c:
            resp = await c.get("/api/v1/events")

        assert resp.headers["x-cache"] == "MISS"

    async def test_x_cache_hit_header(self, client, mock_event_query_service, list_result_empty_cached):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_empty_cached)

        async with client as c:
            resp = await c.get("/api/v1/events")

        assert resp.headers["x-cache"] == "HIT"

    async def test_has_more_true_when_more_pages(
        self, client, mock_event_query_service, list_result_page_of_two_from_five
    ):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_page_of_two_from_five)

        async with client as c:
            resp = await c.get("/api/v1/events?limit=2&offset=0")

        body = resp.json()
        assert body["has_more"] is True
        assert body["limit"] == 2
        assert body["offset"] == 0

    async def test_has_more_false_on_last_page(self, client, mock_event_query_service, list_result_last_page):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_last_page)

        async with client as c:
            resp = await c.get("/api/v1/events?limit=2&offset=2")

        assert resp.json()["has_more"] is False

    async def test_filters_forwarded_to_service(self, client, mock_event_query_service, list_result_empty):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_empty)

        async with client as c:
            await c.get(
                "/api/v1/events",
                params={
                    "symbols": ["AAPL", "MSFT"],
                    "event_type": "earnings",
                    "from_date": "2026-01-01",
                    "to_date": "2026-12-31",
                    "limit": "10",
                    "offset": "5",
                },
            )

        mock_event_query_service.list_events.assert_called_once_with(
            symbols=["AAPL", "MSFT"],
            event_type="earnings",
            from_date=date(2026, 1, 1),
            to_date=date(2026, 12, 31),
            limit=10,
            offset=5,
        )

    async def test_empty_symbols_param_passed_as_none(self, client, mock_event_query_service, list_result_empty):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_empty)

        async with client as c:
            await c.get("/api/v1/events")

        assert mock_event_query_service.list_events.call_args.kwargs["symbols"] is None

    async def test_limit_validation_rejects_zero(self, client):
        async with client as c:
            resp = await c.get("/api/v1/events?limit=0")

        assert resp.status_code == 422

    async def test_limit_validation_rejects_above_500(self, client):
        async with client as c:
            resp = await c.get("/api/v1/events?limit=501")

        assert resp.status_code == 422

    async def test_offset_validation_rejects_negative(self, client):
        async with client as c:
            resp = await c.get("/api/v1/events?offset=-1")

        assert resp.status_code == 422

    async def test_empty_result(self, client, mock_event_query_service, list_result_empty):
        mock_event_query_service.list_events = AsyncMock(return_value=list_result_empty)

        async with client as c:
            resp = await c.get("/api/v1/events")

        body = resp.json()
        assert body["data"] == []
        assert body["total"] == 0
        assert body["has_more"] is False


class TestGetEventById:
    @pytest.fixture(autouse=True)
    def setup(self, test_app, mock_event_query_service):
        test_app.dependency_overrides[get_event_query_service] = lambda: mock_event_query_service
        yield
        test_app.dependency_overrides.clear()

    async def test_returns_event_when_found(self, client, mock_event_query_service, cache_result_miss, event, event_id):
        mock_event_query_service.get_event_by_id = AsyncMock(return_value=cache_result_miss)

        async with client as c:
            resp = await c.get(f"/api/v1/events/{event_id}")

        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == str(event_id)
        assert body["symbol"] == "AAPL"

    async def test_returns_404_when_not_found(self, client, mock_event_query_service, cache_result_not_found):
        mock_event_query_service.get_event_by_id = AsyncMock(return_value=cache_result_not_found)

        async with client as c:
            resp = await c.get(f"/api/v1/events/{uuid.uuid4()}")

        assert resp.status_code == 404
        assert resp.json()["detail"] == "Event not found"

    async def test_x_cache_miss_header(self, client, mock_event_query_service, cache_result_miss, event_id):
        mock_event_query_service.get_event_by_id = AsyncMock(return_value=cache_result_miss)

        async with client as c:
            resp = await c.get(f"/api/v1/events/{event_id}")

        assert resp.headers["x-cache"] == "MISS"

    async def test_x_cache_hit_header(self, client, mock_event_query_service, cache_result_hit, event_id):
        mock_event_query_service.get_event_by_id = AsyncMock(return_value=cache_result_hit)

        async with client as c:
            resp = await c.get(f"/api/v1/events/{event_id}")

        assert resp.headers["x-cache"] == "HIT"

    async def test_invalid_uuid_returns_422(self, client):
        async with client as c:
            resp = await c.get("/api/v1/events/not-a-uuid")

        assert resp.status_code == 422

    async def test_service_called_with_correct_id(self, client, mock_event_query_service, cache_result_miss, event_id):
        mock_event_query_service.get_event_by_id = AsyncMock(return_value=cache_result_miss)

        async with client as c:
            await c.get(f"/api/v1/events/{event_id}")

        mock_event_query_service.get_event_by_id.assert_called_once_with(event_id)


class TestSyncEvents:
    @pytest.fixture(autouse=True)
    def setup(self, test_app, mock_sync_service):
        test_app.dependency_overrides[get_sync_service] = lambda: mock_sync_service
        yield
        test_app.dependency_overrides.clear()

    async def test_sync_returns_result(self, client, mock_sync_service, sync_result):
        mock_sync_service.sync = AsyncMock(return_value=sync_result)

        async with client as c:
            resp = await c.post("/api/v1/events/sync", json={"symbols": ["AAPL"]})

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "completed"
        assert body["symbols_synced"] == ["AAPL"]
        assert body["events_created"] == 5

    async def test_sync_forwards_symbols_and_force(self, client, mock_sync_service, sync_result):
        mock_sync_service.sync = AsyncMock(return_value=sync_result)

        async with client as c:
            await c.post("/api/v1/events/sync", json={"symbols": ["AAPL", "MSFT"], "force": True})

        mock_sync_service.sync.assert_called_once_with(symbols=["AAPL", "MSFT"], force=True)

    async def test_sync_force_defaults_to_false(self, client, mock_sync_service, sync_result):
        mock_sync_service.sync = AsyncMock(return_value=sync_result)

        async with client as c:
            await c.post("/api/v1/events/sync", json={"symbols": ["AAPL"]})

        mock_sync_service.sync.assert_called_once_with(symbols=["AAPL"], force=False)

    async def test_sync_partial_status(self, client, mock_sync_service, partial_sync_result):
        mock_sync_service.sync = AsyncMock(return_value=partial_sync_result)

        async with client as c:
            resp = await c.post("/api/v1/events/sync", json={"symbols": ["AAPL", "MSFT"]})

        body = resp.json()
        assert body["status"] == "partial"
        assert body["symbols_skipped"] == ["MSFT"]
        assert len(body["errors"]) == 1

    async def test_sync_missing_symbols_returns_422(self, client):
        async with client as c:
            resp = await c.post("/api/v1/events/sync", json={})

        assert resp.status_code == 422


class TestHealthCheck:
    @pytest.fixture(autouse=True)
    def setup(self, test_app, mock_health_service):
        test_app.dependency_overrides[get_health_service] = lambda: mock_health_service
        yield
        test_app.dependency_overrides.clear()

    async def test_healthy_response(self, client, mock_health_service, healthy_dto):
        mock_health_service.check = AsyncMock(return_value=healthy_dto)

        async with client as c:
            resp = await c.get("/api/v1/health")

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["redis"] == "ok"
        assert body["db"] == "ok"

    async def test_degraded_response(self, client, mock_health_service, degraded_dto):
        mock_health_service.check = AsyncMock(return_value=degraded_dto)

        async with client as c:
            resp = await c.get("/api/v1/health")

        body = resp.json()
        assert body["status"] == "degraded"
        assert body["redis"] == "error"
        assert body["db"] == "ok"
