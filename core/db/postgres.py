
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterable
import pymysql
from pymysql.cursors import DictCursor

from core.config.settings import settings


def _conn_kwargs(database: str | None = None):
    return dict(
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=database or settings.APP_DB_NAME,
        cursorclass=DictCursor,
        autocommit=False,
        charset='utf8mb4',
    )


@contextmanager
def get_conn(autocommit: bool = False, database: str | None = None):
    conn = pymysql.connect(**_conn_kwargs(database=database))
    conn.autocommit(autocommit)
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(query: str, params: tuple = (), database: str | None = None):
    with get_conn(database=database) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchall()


def fetch_one(query: str, params: tuple = (), database: str | None = None):
    with get_conn(database=database) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchone()


def execute(query: str, params: tuple = (), database: str | None = None) -> int:
    with get_conn(database=database) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.rowcount


def execute_many(query: str, rows: Iterable[tuple], database: str | None = None) -> None:
    with get_conn(database=database) as conn:
        with conn.cursor() as cur:
            cur.executemany(query, rows)


def claim_raw_signatures(limit: int, stale_minutes: int):
    with get_conn(database=settings.RAW_DB_NAME) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT signature, slot, seen_at, attempts
                FROM raw_signatures
                WHERE processed = FALSE
                  AND (processing_started_at IS NULL OR processing_started_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s MINUTE))
                ORDER BY seen_at ASC
                LIMIT %s
                FOR UPDATE SKIP LOCKED
                """,
                (stale_minutes, limit),
            )
            rows = cur.fetchall()
            if not rows:
                return []
            sigs = [row['signature'] for row in rows]
            placeholders = ','.join(['%s'] * len(sigs))
            cur.execute(
                f"UPDATE raw_signatures SET processing_started_at = UTC_TIMESTAMP(), attempts = attempts + 1 WHERE signature IN ({placeholders})",
                tuple(sigs),
            )
            return rows
