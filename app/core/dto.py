import uuid
from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, field_validator


class SyncStatus(str, Enum):
    OK      = "ok"
    PARTIAL = "partial"

class HealthStatus(str, Enum):
    OK       = "ok"
    DEGRADED = "degraded"

class ComponentStatus(str, Enum):
    OK    = "ok"
    ERROR = "error"


class EventDto(BaseModel):
    id: uuid.UUID | None = None
    symbol: str
    event_type: str
    event_date: date
    title: str
    details: dict[str, Any] = {}
    created_at: datetime | None = None

    @field_validator("symbol")
    @classmethod
    def normalise_symbol(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("event_type")
    @classmethod
    def normalise_event_type(cls, v: str) -> str:
        return v.strip().lower()

class CacheResult(BaseModel):
    data: list[EventDto] | EventDto | None
    cache_hit: bool


class SyncResultDto(BaseModel):
    status: SyncStatus
    symbols_synced: list[str]
    symbols_skipped: list[str]
    events_created: int
    events_updated: int
    errors: list[str]

class ProviderFetchResultsDto(BaseModel):
    status: SyncStatus
    errors: list[str]
    data: list[EventDto]


class HealthDto(BaseModel):
    status: HealthStatus
    redis: ComponentStatus
    db: ComponentStatus