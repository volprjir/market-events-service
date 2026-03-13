from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://assessment:assessment@localhost:5433/events_db"
    redis_url: str = "redis://localhost:6380"
    provider_a_api_key: str = "test-key-a"
    provider_b_api_key: str = "test-key-b"
    max_retries: int = 3
    max_pages: int = 10
    log_level: str = "INFO"
    env: str = "development"
    workers: int = 1

    cache_ttl_seconds: int = 300  # 5 minutes

    sync_cooldown_seconds: int = 3600

    app_port: int = 8000
    app_host: str = "0.0.0.0"
    app_title: str = "Market Events Service"
    app_version: str = "0.1.0"

    # CORS — wildcard origin disables allow_credentials (CORS spec requirement)
    allowed_origins: list[str] = ["*"]

    # Rate limiting — in-process only; replace with Redis-backed limiter for multi-worker
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 200
    rate_limit_period_seconds: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
