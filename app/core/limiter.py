import logging

from fastapi import FastAPI
from slowapi import Limiter
from slowapi.middleware import SlowAPIASGIMiddleware
from slowapi.util import get_remote_address

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


def build_rate_limit_string(settings: Settings) -> str:
    n = settings.rate_limit_requests
    seconds = settings.rate_limit_period_seconds
    MAP = {1: "second", 60: "minute", 3600: "hour", 86400: "day"}
    period = MAP.get(seconds, f"{seconds} second")
    return f"{n} per {period}"


def setup_rate_limiting(app: FastAPI) -> None:
    settings = get_settings()

    if not settings.rate_limit_enabled:
        return

    if not settings.redis_url:
        logger.warning(
            "RATE_LIMIT_ENABLED=true but REDIS_URL is not set — rate limiting disabled"
        )
        return

    limit_string = build_rate_limit_string(settings)
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=[limit_string],
        storage_uri=settings.redis_url,
    )
    app.state.limiter = limiter
    app.add_middleware(SlowAPIASGIMiddleware)
    logger.info(
        "Rate limiting enabled: %s (Redis: %s)",
        limit_string,
        settings.redis_url,
    )
