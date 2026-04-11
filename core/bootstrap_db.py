
from __future__ import annotations

from pathlib import Path
import pymysql

from core.config.settings import settings


def main() -> None:
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        autocommit=True,
        charset='utf8mb4',
    )
    try:
        sql = Path('core/db/schema_mysql.sql').read_text(encoding='utf-8')
        with conn.cursor() as cur:
            for stmt in [s.strip() for s in sql.split(';') if s.strip()]:
                cur.execute(stmt)
        print('MySQL bootstrap complete.')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
