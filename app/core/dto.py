from datetime import date
from typing import Any

from pydantic import BaseModel, field_validator


class EventDto(BaseModel):
    symbol: str
    event_type: str
    event_date: date
    title: str
    details: dict[str, Any] = {}

    @field_validator("symbol")
    @classmethod
    def normalise_symbol(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("event_type")
    @classmethod
    def normalise_event_type(cls, v: str) -> str:
        return v.strip().lower()
