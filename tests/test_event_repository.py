from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.dto import EventDto
from app.repositories.event_repository import EventRepository


@pytest.fixture
def session_all_inserts():
    session = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.all.return_value = [True, True]
    execute_result = MagicMock()
    execute_result.scalars.return_value = scalar_result
    session.execute = AsyncMock(return_value=execute_result)
    return session


@pytest.fixture
def session_update_only():
    session = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.all.return_value = [False]
    execute_result = MagicMock()
    execute_result.scalars.return_value = scalar_result
    session.execute = AsyncMock(return_value=execute_result)
    return session


@pytest.fixture
def session_mixed():
    session = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.all.return_value = [True, False, False]
    execute_result = MagicMock()
    execute_result.scalars.return_value = scalar_result
    session.execute = AsyncMock(return_value=execute_result)
    return session


async def test_upsert_empty_batch():
    session = AsyncMock()
    repo = EventRepository(session)
    created, updated = await repo.upsert_events([])
    assert (created, updated) == (0, 0)
    session.execute.assert_not_called()


async def test_upsert_insert_only(event, session_all_inserts):
    """All events are new — every row reports xmax = 0 (is_insert = True)."""
    msft = EventDto(symbol="MSFT", event_type="earnings", event_date=date(2026, 4, 1), title="Test event", details={})
    repo = EventRepository(session_all_inserts)

    created, updated = await repo.upsert_events([event, msft])

    assert created == 2
    assert updated == 0
    session_all_inserts.execute.assert_awaited_once()


async def test_upsert_update_only(event, session_update_only):
    """All events already exist — every row reports xmax != 0 (is_insert = False)."""
    repo = EventRepository(session_update_only)

    created, updated = await repo.upsert_events([event])

    assert created == 0
    assert updated == 1


async def test_upsert_mixed_batch(event, session_mixed):
    """Some events are new, some already exist."""
    msft = EventDto(symbol="MSFT", event_type="earnings", event_date=date(2026, 4, 1), title="Test event", details={})
    goog = EventDto(symbol="GOOG", event_type="dividend", event_date=date(2026, 4, 1), title="Test event", details={})
    # AAPL is new, MSFT and GOOG are updates.
    repo = EventRepository(session_mixed)

    created, updated = await repo.upsert_events([event, msft, goog])

    assert created == 1
    assert updated == 2
