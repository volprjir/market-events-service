from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dto import EventDto
from app.models.event import Event
from app.repositories import EventRepositoryProtocol


class EventRepository(EventRepositoryProtocol):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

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
