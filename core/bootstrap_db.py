from __future__ import annotations

from pathlib import Path

import pymysql
from pymysql.constants import CLIENT

from core.config.settings import settings


def run_sql_file(cur, sql_text: str) -> None:
    for stmt in [s.strip() for s in sql_text.split(";") if s.strip()]:
        cur.execute(stmt)


def main() -> None:
    app_db = settings.APP_DB_NAME
    raw_db = settings.RAW_DB_NAME

    schema_path = Path(__file__).resolve().parent / "db" / "schema_mysql.sql"
    sql = schema_path.read_text(encoding="utf-8")

    connect_kwargs = {
        "autocommit": True,
        "charset": "utf8mb4",
        "client_flag": CLIENT.MULTI_STATEMENTS,
    }

    if getattr(settings, "MYSQL_URL", None):
        connect_kwargs["host"] = None
        conn = pymysql.connect(
            **{
                "user": None,
                "password": None,
                "database": None,
                "autocommit": True,
                "charset": "utf8mb4",
                "client_flag": CLIENT.MULTI_STATEMENTS,
                "defer_connect": False,
                "host": settings.MYSQL_HOST,
                "port": int(settings.MYSQL_PORT),
                "user": settings.MYSQL_USER,
                "password": settings.MYSQL_PASSWORD,
            }
        )
    else:
        conn = pymysql.connect(
            host=settings.MYSQL_HOST,
            port=int(settings.MYSQL_PORT),
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            autocommit=True,
            charset="utf8mb4",
            client_flag=CLIENT.MULTI_STATEMENTS,
        )

    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{raw_db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{app_db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")

            cur.execute(f"USE `{raw_db}`")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS raw_signatures (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    signature VARCHAR(128) NOT NULL UNIQUE,
                    slot BIGINT NULL,
                    wallet_address VARCHAR(128) NULL,
                    source VARCHAR(64) NULL,
                    status VARCHAR(32) NOT NULL DEFAULT 'queued',
                    payload JSON NULL,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cur.execute(f"USE `{app_db}`")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS alerts_sent (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    dedupe_key VARCHAR(255) NOT NULL UNIQUE,
                    alert_type VARCHAR(64) NULL,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            run_sql_file(cur, sql)

        print("MySQL bootstrap complete.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
