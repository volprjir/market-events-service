from enum import Enum


class SyncStatus(str, Enum):
    COMPLETED = "completed"
    PARTIAL   = "partial"

class HealthStatus(str, Enum):
    OK       = "ok"
    DEGRADED = "degraded"

class ComponentStatus(str, Enum):
    OK    = "ok"
    ERROR = "error"