from datetime import date

import pytest

from app.core.dto import EventDto
from app.services.provider_a_service import ProviderAService
from app.services.provider_b_service import ProviderBService


@pytest.fixture
def event() -> EventDto:
    return EventDto(symbol="AAPL", event_type="earnings", event_date=date(2026, 4, 1), title="Test event", details={})


@pytest.fixture
def provider_a_service() -> ProviderAService:
    """As the provider here is already mock, I'll use that for testing. Otherwise there should be a mock."""
    return ProviderAService(api_key="test-key", max_retries=3)


@pytest.fixture
def provider_b_service() -> ProviderBService:
    """As the provider here is already mock, I'll use that for testing. Otherwise there should be a mock."""
    return ProviderBService(api_key="test-key", max_retries=3, max_pages=5)
