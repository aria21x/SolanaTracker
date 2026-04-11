from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str | None = None

    MYSQL_HOST: str = "127.0.0.1"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "root"
    MYSQL_PASSWORD: str = ""
    APP_DB_NAME: str = "solana_tracker_app"
    RAW_DB_NAME: str = "solana_tracker_raw"

    API_PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    REDIS_URL: str = "redis://localhost:6379/0"
    HELIUS_API_KEY: str = ""
    HELIUS_RPC_URL: str = ""
    DISCORD_WEBHOOK_URL: str = ""

    ENABLE_ENTITY_SYNC: bool = False
    extra_stable_mints: List[str] = Field(default_factory=list)

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()
