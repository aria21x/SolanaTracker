
# Solana Insider Tracker — merged MySQL service

This package merges the API server, enrich worker, scoring worker, and alert worker into one Python service.
The Rust ingestor is kept separate.

## Railway variables
- MYSQL_HOST
- MYSQL_PORT
- MYSQL_USER
- MYSQL_PASSWORD
- APP_DB_NAME
- RAW_DB_NAME
- REDIS_URL
- HELIUS_API_KEY
- HELIUS_RPC_URL
- DISCORD_WEBHOOK_URL

## Bootstrap
python scripts/bootstrap_db.py

## Start
uvicorn apps.merged_service.main:app --host 0.0.0.0 --port $PORT
