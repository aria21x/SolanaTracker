
from __future__ import annotations

from functools import cached_property
from typing import Set

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
class Settings(BaseSettings):
    DATABASE_URL: str | None = None

    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "root"
    MYSQL_PASSWORD: str = ""
    APP_DB_NAME: str = "solana_tracker_app"
    RAW_DB_NAME: str = "solana_tracker_raw"

    API_PORT: int = 8000

    REDIS_URL: str = "redis://localhost:6379/0"
    HELIUS_API_KEY: str = ""
    HELIUS_RPC_URL: str = ""
    DISCORD_WEBHOOK_URL: str = ""

    # this is the missing field causing the crash
    extra_stable_mints: List[str] = Field(default_factory=list)

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()
    MYSQL_HOST: str = '127.0.0.1'
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = 'root'
    MYSQL_PASSWORD: str = ''
    MYSQL_DB: str = 'solana_tracker_app'
    RAW_DB_NAME: str = 'solana_tracker_raw'
    APP_DB_NAME: str = 'solana_tracker_app'
    DATABASE_URL: str | None = None

    REDIS_URL: str = 'redis://localhost:6379/0'
    HELIUS_API_KEY: str = ''
    HELIUS_RPC_URL: str = 'https://mainnet.helius-rpc.com/?api-key='
    HELIUS_WSS_URL: str = ''
    DISCORD_WEBHOOK_URL: str = ''
    LOG_LEVEL: str = 'INFO'
    LABEL_BOOK_PATH: str = 'data/address_labels.sample.json'

    ENABLE_ENTITY_SYNC: bool = True
    ENABLE_UNKNOWN_PROGRAM_LOGGING: bool = True
    ENABLE_FEE_PAYER_AS_DEPLOYER_HEURISTIC: bool = True
    ENABLE_ADDRESS_HISTORY_ENRICHMENT: bool = False

    SIGNATURE_BATCH_SIZE: int = 50
    ENRICH_WORKER_POLL_SECONDS: int = 3
    SCORING_WORKER_POLL_SECONDS: int = 3
    ALERT_WORKER_POLL_SECONDS: int = 3
    STALE_PROCESSING_MINUTES: int = 15
    MAX_ALERT_ROWS_PER_POLL: int = 100

    MIN_USD_ALERT: float = 100.0
    MIN_ALERT_CONFIDENCE: float = 0.6
    MIN_WALLET_SCORE: float = 5.0
    MIN_TOKEN_CLUSTER_BUYS: int = 1
    MIN_TOKEN_BUY_VELOCITY: int = 1
    MIN_TOKEN_UNIQUE_BUYERS: int = 1
    ALERT_COOLDOWN_SECONDS: int = 1800
    ALERT_ALLOWED_LAUNCH_STAGES: str = 'fresh,heating,mature'

    FRESH_BUY_WINDOW_MINUTES: int = 30
    LOT_METHOD: str = 'fifo'
    COBUY_WINDOW_SECONDS: int = 600
    EXACT_COBUY_WINDOW_SECONDS: int = 120
    MAX_SHARED_FUNDING_LOOKBACK_DAYS: int = 30
    DEFAULT_SOL_PRICE_USD: float = 150.0
    ADDRESS_HISTORY_LIMIT: int = 50
    WS_PING_INTERVAL: int = 20

    @cached_property
    def mysql_dsn(self) -> str:
        if self.DATABASE_URL and self.DATABASE_URL.startswith('mysql'):
            return self.DATABASE_URL
        password = self.MYSQL_PASSWORD or ''
        auth = f"{self.MYSQL_USER}:{password}@" if password else f"{self.MYSQL_USER}@"
        return f"mysql+pymysql://{auth}{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DB}"

    @property
    def alert_allowed_launch_stages(self) -> Set[str]:
        return {s.strip().lower() for s in self.ALERT_ALLOWED_LAUNCH_STAGES.split(',') if s.strip()}


settings = Settings()
