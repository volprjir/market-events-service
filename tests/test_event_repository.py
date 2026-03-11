from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.dto import EventDto
from app.repositories.event_repository import EventRepository


def _make_event(symbol="AAPL", event_type="earnings", event_date=date(2026, 4, 1), title="Test") -> EventDto:
    return EventDto(symbol=symbol, event_type=event_type, event_date=event_date, title=title)


def _make_session(is_insert_flags: list[bool]) -> AsyncMock:
    """Build a mock AsyncSession whose execute() returns the given xmax flags."""
    session = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.all.return_value = is_insert_flags
    execute_result = MagicMock()
    execute_result.scalars.return_value = scalar_result
    session.execute = AsyncMock(return_value=execute_result)
    return session


@pytest.mark.asyncio
async def test_upsert_empty_batch():
    session = AsyncMock()
    repo = EventRepository(session)
    created, updated = await repo.upsert_events([])
    assert (created, updated) == (0, 0)
    session.execute.assert_not_called()


@pytest.mark.asyncio
async def test_upsert_insert_only():
    """All events are new — every row reports xmax = 0 (is_insert = True)."""
    events = [_make_event("AAPL"), _make_event("MSFT", event_date=date(2026, 5, 1))]
    session = _make_session(is_insert_flags=[True, True])
    repo = EventRepository(session)

    created, updated = await repo.upsert_events(events)

    assert created == 2
    assert updated == 0
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_upsert_update_only():
    """All events already exist — every row reports xmax != 0 (is_insert = False)."""
    events = [_make_event("AAPL")]
    session = _make_session(is_insert_flags=[False])
    repo = EventRepository(session)

    created, updated = await repo.upsert_events(events)

    assert created == 0
    assert updated == 1


@pytest.mark.asyncio
async def test_upsert_mixed_batch():
    """Some events are new, some already exist."""
    events = [
        _make_event("AAPL"),
        _make_event("MSFT", event_date=date(2026, 5, 1)),
        _make_event("GOOG", event_type="dividend", event_date=date(2026, 6, 1)),
    ]
    # AAPL is new, MSFT and GOOG are updates.
    session = _make_session(is_insert_flags=[True, False, False])
    repo = EventRepository(session)

    created, updated = await repo.upsert_events(events)

    assert created == 1
    assert updated == 2
