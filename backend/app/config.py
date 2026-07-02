from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://wafindor:wafindor@localhost:5432/wafindor"

    # Key for the dashboard / admin operations. Must be set in production.
    admin_api_key: str = Field(default="change-me", min_length=8)

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]

    # Upload limits per request
    max_readings_per_batch: int = 5000
    max_positions_per_batch: int = 2000

    # How many raw readings per sensor we forward to the dashboard per batch.
    # The full data is stored, the live feed is just for charts.
    live_readings_per_batch: int = 25


@lru_cache
def get_settings() -> Settings:
    return Settings()
