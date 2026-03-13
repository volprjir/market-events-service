import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dto import ComponentStatus, HealthDto, HealthStatus
from app.repositories.interfaces import CacheProtocol


class HealthService:
    def __init__(self, cache: CacheProtocol, session: AsyncSession) -> None:
        self._cache = cache
        self._session = session
        self._logger = logging.getLogger(__name__)

    async def check(self) -> HealthDto:
        redis_ok = await self._check_redis()
        db_ok = await self._check_db()
        return HealthDto(
            status=HealthStatus.OK if redis_ok and db_ok else HealthStatus.DEGRADED,
            redis=ComponentStatus.OK if redis_ok else ComponentStatus.ERROR,
            db=ComponentStatus.OK if db_ok else ComponentStatus.ERROR,
        )

    async def _check_redis(self) -> bool:
        try:
            await self._cache.size()
            return True
        except Exception as exc:
            self._logger.warning("Redis health check failed: %s", exc)
            return False

    async def _check_db(self) -> bool:
        try:
            await self._session.execute(text("SELECT 1"))
            return True
        except Exception as exc:
            self._logger.warning("DB health check failed: %s", exc)
            return False
