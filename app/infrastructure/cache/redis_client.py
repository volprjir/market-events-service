import json
import logging
from typing import Any

from app.repositories import CacheProtocol


class RedisCache(CacheProtocol):
    """Redis-backed cache using ``redis.asyncio``.

    Values are JSON-serialised before storage (``default=str`` handles
    ``datetime`` objects).  Tuples round-trip as lists, which is harmless
    given how callers consume the cached data.

    The ``redis.asyncio.Redis`` client manages its own connection pool; no
    explicit lifecycle management is required.
    """

    def __init__(self, url: str, default_ttl_seconds: int = 300) -> None:
        import redis.asyncio as aioredis

        self._logger = logging.getLogger(__name__)
        self._default_ttl_seconds = default_ttl_seconds
        self._redis: aioredis.Redis = aioredis.Redis.from_url(
            url, encoding="utf-8", decode_responses=True
        )
        self._logger.debug(f"Connected to {url}")

    async def get(self, key: str) -> Any | None:
        """Fetch and JSON-deserialise the value for *key*.

        Args:
            key: Redis key to fetch.

        Returns:
            Deserialised value, or None if absent or on JSON error.
        """
        self._logger.debug(f"Getting {key}")
        raw = await self._redis.get(key)
        if raw is None:
            return None
        try:
            data = json.loads(raw)
            self._logger.debug(f"Fetched {key} = {data}")
            return data
        except (json.JSONDecodeError, TypeError):
            self._logger.warning(f"Failed to decode JSON for key {key}: {raw}")
            return None

    async def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        """JSON-serialise *value* and store it under *key*.

        Args:
            key: Redis key.
            value: JSON-serialisable value; datetime is coerced to str.
            ttl_seconds: Redis EXPIRE in seconds; None means no expiry.
        """
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl_seconds
        self._logger.debug(f"Setting {key} to {value} with TTL {ttl} seconds")
        payload = json.dumps(value, default=str)
        await self._redis.set(key, payload, ex=ttl)

    async def delete(self, key: str) -> bool:
        """Delete *key* from Redis.

        Args:
            key: Redis key to delete.

        Returns:
            True if the key existed and was deleted.
        """
        removed: int = await self._redis.delete(key)
        self._logger.debug(f"Deleting {key}")
        return removed > 0

    async def delete_pattern(self, prefix: str) -> int:
        """Delete all keys with the given *prefix* using SCAN.

        Args:
            prefix: Key prefix passed to SCAN_ITER.

        Returns:
            Number of keys deleted.
        """
        count = 0
        self._logger.debug(f"Deleting {prefix}")
        async for key in self._redis.scan_iter(f"{prefix}*"):
            await self._redis.delete(key)
            count += 1
        self._logger.debug(f"Deleted {count} keys")
        return count

    async def clear(self) -> None:
        """Flush the current Redis database."""
        self._logger.info("Flushing Redis database")
        await self._redis.flushdb()

    async def size(self) -> int:
        """Return the total number of keys in the Redis database.

        Returns:
            Key count from DBSIZE.
        """
        return await self._redis.dbsize()

    async def close(self) -> None:
        """Close the underlying connection pool (call on shutdown if desired)."""
        self._logger.debug("Closing Redis database")
        await self._redis.aclose()
