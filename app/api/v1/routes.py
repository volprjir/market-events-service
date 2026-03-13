import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.v1.schemas import EventListResponse, EventResponse, SyncRequest
from app.core.dependencies import get_event_query_service, get_sync_service
from app.core.dto import SyncResultDto
from app.services.event_query_service import EventQueryService
from app.services.sync_service import SyncService

router = APIRouter()


@router.post("/events/sync", response_model=SyncResultDto)
async def sync_events(
    body: SyncRequest,
    service: SyncService = Depends(get_sync_service),
) -> SyncResultDto:
    return await service.sync(symbols=body.symbols, force=body.force)


@router.get("/events", response_model=EventListResponse)
async def get_events(
    response: Response,
    symbols: list[str] = Query(default=[]),
    event_type: str | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    service: EventQueryService = Depends(get_event_query_service),
) -> EventListResponse:
    result = await service.list_events(
        symbols=symbols or None,
        event_type=event_type,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    response.headers["X-Cache"] = "HIT" if result.cache_hit else "MISS"
    return EventListResponse(
        data=[EventResponse(**e.model_dump()) for e in result.data],
        total=result.total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < result.total,
    )


@router.get("/events/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: uuid.UUID,
    response: Response,
    service: EventQueryService = Depends(get_event_query_service),
) -> EventResponse:
    result = await service.get_event_by_id(event_id)
    if result.data is None:
        raise HTTPException(status_code=404, detail="Event not found")
    response.headers["X-Cache"] = "HIT" if result.cache_hit else "MISS"
    return EventResponse(**result.data.model_dump())
