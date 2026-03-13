import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from app.core.enums import HealthStatus, ComponentStatus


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