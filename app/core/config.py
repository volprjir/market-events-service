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

    # Cache TTLs in seconds
    cache_list_ttl: int = 300   # 5 minutes
    cache_single_ttl: int = 600  # 10 minutes

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
