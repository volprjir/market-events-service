import uuid
from datetime import date, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.dto import EventDto
from app.repositories.event_repository import EventRepository


@pytest.fixture
def event_row():
    row = MagicMock()
    row.id = uuid.uuid4()
    row.symbol = "AAPL"
    row.event_type = "earnings"
    row.event_date = date(2026, 4, 1)
    row.title = "Test event"
    row.details = {}
    row.created_at = datetime(2026, 3, 1, 12, 0, 0)
    return row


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


class TestListEvents:
    async def test_no_filters_returns_all_rows(self, event_row):
        scalar_result = MagicMock()
        scalar_result.all.return_value = [event_row]
        execute_result = MagicMock()
        execute_result.scalars.return_value = scalar_result
        session = AsyncMock()
        session.execute = AsyncMock(return_value=execute_result)

        repo = EventRepository(session)
        result = await repo.list_events()

        session.execute.assert_awaited_once()
        assert len(result) == 1

    async def test_empty_result_returns_empty_list(self):
        scalar_result = MagicMock()
        scalar_result.all.return_value = []
        execute_result = MagicMock()
        execute_result.scalars.return_value = scalar_result
        session = AsyncMock()
        session.execute = AsyncMock(return_value=execute_result)

        repo = EventRepository(session)
        result = await repo.list_events()

        assert result == []

    async def test_dto_fields_mapped_correctly(self, event_row):
        scalar_result = MagicMock()
        scalar_result.all.return_value = [event_row]
        execute_result = MagicMock()
        execute_result.scalars.return_value = scalar_result
        session = AsyncMock()
        session.execute = AsyncMock(return_value=execute_result)

        repo = EventRepository(session)
        result = await repo.list_events()

        dto = result[0]
        assert dto.id == event_row.id
        assert dto.symbol == event_row.symbol
        assert dto.event_type == event_row.event_type
        assert dto.event_date == event_row.event_date
        assert dto.title == event_row.title
        assert dto.details == event_row.details
        assert dto.created_at == event_row.created_at


class TestGetEventById:
    async def test_returns_event_when_found(self, event_row):
        execute_result = MagicMock()
        execute_result.scalar_one_or_none.return_value = event_row
        session = AsyncMock()
        session.execute = AsyncMock(return_value=execute_result)

        repo = EventRepository(session)
        result = await repo.get_event_by_id(event_row.id)

        assert result is not None
        assert isinstance(result, EventDto)

    async def test_returns_none_when_not_found(self):
        execute_result = MagicMock()
        execute_result.scalar_one_or_none.return_value = None
        session = AsyncMock()
        session.execute = AsyncMock(return_value=execute_result)

        repo = EventRepository(session)
        result = await repo.get_event_by_id(uuid.uuid4())

        assert result is None

    async def test_dto_fields_mapped_correctly(self, event_row):
        execute_result = MagicMock()
        execute_result.scalar_one_or_none.return_value = event_row
        session = AsyncMock()
        session.execute = AsyncMock(return_value=execute_result)

        repo = EventRepository(session)
        result = await repo.get_event_by_id(event_row.id)

        assert result.id == event_row.id
        assert result.symbol == event_row.symbol
        assert result.event_type == event_row.event_type
        assert result.event_date == event_row.event_date
        assert result.title == event_row.title
        assert result.details == event_row.details
        assert result.created_at == event_row.created_at
