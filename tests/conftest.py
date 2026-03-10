from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.dto import EventDto
from app.services.provider_a_service import ProviderAService
from app.services.provider_b_service import ProviderBService


@pytest.fixture
def make_event():
    """Return a factory that creates EventDto instances with sensible defaults."""

    def _factory(
        symbol: str = "AAPL",
        event_type: str = "earnings",
        event_date: date = date(2026, 4, 1),
        title: str = "Test event",
        details: dict | None = None,
    ) -> EventDto:
        return EventDto(
            symbol=symbol,
            event_type=event_type,
            event_date=event_date,
            title=title,
            details=details or {},
        )

    return _factory


@pytest.fixture
def make_async_cm():
    """Return a factory that wraps an AsyncMock instance in an async context-manager."""

    def _factory(instance: AsyncMock) -> MagicMock:
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=instance)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    return _factory


@pytest.fixture
def provider_a_service() -> ProviderAService:
    """As the provider here is already mock, I'll use that for testing. Otherwise there should be a mock."""
    return ProviderAService(api_key="test-key", max_retries=3)


@pytest.fixture
def provider_b_service() -> ProviderBService:
    """As the provider here is already mock, I'll use that for testing. Otherwise there should be a mock."""
    return ProviderBService(api_key="test-key", max_retries=3, max_pages=5)
