import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from app.core.enums import ComponentStatus, HealthStatus


class SyncRequest(BaseModel):
    symbols: list[str]
    force: bool = False


class EventResponse(BaseModel):
    id: uuid.UUID | None
    symbol: str
    event_type: str
    event_date: date
    title: str
    details: dict[str, Any]
    created_at: datetime | None


class HealthResponse(BaseModel):
    status: HealthStatus
    redis: ComponentStatus
    db: ComponentStatus


class EventListResponse(BaseModel):
    data: list[EventResponse]
    total: int
    limit: int
    offset: int
    has_more: bool
