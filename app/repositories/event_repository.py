import logging
import uuid
from datetime import date

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dto import EventDto
from app.models.event import Event
from app.repositories.interfaces import EventRepositoryProtocol


class EventRepository(EventRepositoryProtocol):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._logger = logging.getLogger(__name__)

    async def upsert_events(self, events: list[EventDto]) -> tuple[int, int]:
        """Upsert a batch of events. Returns (created, updated).

        Uses a single INSERT ... ON CONFLICT DO UPDATE ... RETURNING statement.
        The PostgreSQL system column ``xmax`` distinguishes inserts from updates:
        ``xmax = 0`` on the returned row means it was newly inserted; non-zero
        means an existing row was updated.
        """
        if not events:
            return 0, 0

        rows = [
            {
                "symbol": e.symbol,
                "event_type": e.event_type,
                "event_date": e.event_date,
                "title": e.title,
                "details": e.details,
            }
            for e in events
        ]

        insert_stmt = pg_insert(Event).values(rows)
        stmt = insert_stmt.on_conflict_do_update(
            index_elements=["symbol", "event_type", "event_date"],
            set_={
                "title": insert_stmt.excluded.title,
                "details": insert_stmt.excluded.details,
            },
        ).returning(text("(xmax = 0) AS is_insert"))

        result = await self._session.execute(stmt)
        is_insert_flags = result.scalars().all()

        created = sum(is_insert_flags)
        updated = len(is_insert_flags) - created
        return created, updated

    def _apply_filters(self, stmt, symbols, event_type, from_date, to_date):
        if symbols:
            stmt = stmt.where(Event.symbol.in_(symbols))
        if event_type:
            stmt = stmt.where(Event.event_type == event_type)
        if from_date:
            stmt = stmt.where(Event.event_date >= from_date)
        if to_date:
            stmt = stmt.where(Event.event_date <= to_date)
        return stmt

    async def list_events(
        self,
        symbols: list[str] | None = None,
        event_type: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EventDto], int]:
        """Return (events, total) matching the given filters using a single window-function query."""
        self._logger.debug(
            "list_events query: symbols=%s event_type=%s from_date=%s to_date=%s limit=%d offset=%d",
            symbols,
            event_type,
            from_date,
            to_date,
            limit,
            offset,
        )
        count_col = func.count().over().label("total")
        stmt = self._apply_filters(select(Event, count_col), symbols, event_type, from_date, to_date)
        stmt = stmt.limit(limit).offset(offset)

        result = await self._session.execute(stmt)
        rows = result.all()
        self._logger.debug("list_events returned %d rows", len(rows))
        if not rows:
            return [], 0
        total = rows[0][1]
        return [
            EventDto(
                id=row[0].id,
                symbol=row[0].symbol,
                event_type=row[0].event_type,
                event_date=row[0].event_date,
                title=row[0].title,
                details=row[0].details,
                created_at=row[0].created_at,
            )
            for row in rows
        ], total

    async def get_event_by_id(self, event_id: uuid.UUID) -> EventDto | None:
        """Return a single event by primary key, or None if not found."""
        stmt = select(Event).where(Event.id == event_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return EventDto(
            id=row.id,
            symbol=row.symbol,
            event_type=row.event_type,
            event_date=row.event_date,
            title=row.title,
            details=row.details,
            created_at=row.created_at,
        )
