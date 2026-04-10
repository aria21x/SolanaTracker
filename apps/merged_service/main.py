
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI

from core.alerts.dedupe import already_sent, mark_sent
from core.alerts.discord import send_trade_alert
from core.config.settings import settings
from core.db.postgres import execute, fetch_all, fetch_one
from core.db.redis import enqueue_wallet_for_scoring, pop_wallets_for_scoring
from core.enrichers.enhanced_tx import EnhancedTxClient
from core.intelligence.cluster_builder import cluster_count_for_token, update_edges_for_wallet
from core.intelligence.deployer_tracker import maybe_record_deployer
from core.intelligence.entity_resolver import sync_label_book_to_db, touch_wallet_entity
from core.intelligence.funder_tracker import maybe_backfill_funder, maybe_record_funder
from core.intelligence.launch_detector import update_launch_state
from core.intelligence.unknown_programs import record_unknown_programs
from core.intelligence.wallet_profiler import upsert_wallet_trade
from core.parsers.tx_normalizer import normalize_enhanced_tx
from core.scoring.wallet_score import recompute_wallet_score
from core.services.replay_service import get_unprocessed_signatures, mark_processed, release_signature
from core.services.watchlist_service import top_wallets
from core.utils.logging import setup_logging

logger = logging.getLogger(__name__)


def ts_to_dt(ts):
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def token_buy_velocity(mint: str, ref_time=None) -> int:
    ref_time = ref_time or datetime.now(timezone.utc)
    row = fetch_one(
        "SELECT COUNT(*) AS c FROM trades WHERE mint = %s AND side = 'buy' AND block_time BETWEEN DATE_SUB(%s, INTERVAL 10 MINUTE) AND %s",
        (mint, ref_time, ref_time),
    )
    return int(row['c']) if row else 0


def token_unique_buyers(mint: str, ref_time=None) -> int:
    ref_time = ref_time or datetime.now(timezone.utc)
    row = fetch_one(
        "SELECT COUNT(DISTINCT wallet_address) AS c FROM trades WHERE mint = %s AND side = 'buy' AND block_time BETWEEN DATE_SUB(%s, INTERVAL 20 MINUTE) AND %s",
        (mint, ref_time, ref_time),
    )
    return int(row['c']) if row else 0


def compute_alert_priority(event: dict, wallet_score: float, clusters: int, velocity: int, buyers: int, launch: dict) -> float:
    return round(
        (float(event.get('confidence') or 0) * 35.0)
        + min(wallet_score, 100.0) * 0.35
        + min(clusters, 10) * 2.0
        + min(velocity, 10) * 1.5
        + min(buyers, 10) * 1.5
        + float(launch.get('launch_confidence') or 0) * 20.0,
        2,
    )


async def _process_signature(sig: str, tx: dict) -> None:
    event_time = ts_to_dt(tx.get('timestamp'))
    execute(
        f"INSERT INTO {settings.RAW_DB_NAME}.raw_transactions (signature, slot, block_time, payload_json) VALUES (%s, %s, %s, %s) ON DUPLICATE KEY UPDATE slot=COALESCE(VALUES(slot), slot), block_time=COALESCE(VALUES(block_time), block_time), payload_json=VALUES(payload_json)",
        (sig, tx.get('slot'), event_time, json.dumps(tx)),
    )
    events = normalize_enhanced_tx(tx)
    record_unknown_programs(tx, events)
    if not events:
        mark_processed(sig)
        return

    for event in events:
        event['block_time'] = ts_to_dt(event['block_time'])
        maybe_record_funder(event['wallet_address'], tx)
        if settings.ENABLE_ADDRESS_HISTORY_ENRICHMENT:
            await maybe_backfill_funder(event['wallet_address'])
        if event.get('venue') and event.get('venue') != 'unknown':
            touch_wallet_entity(event['wallet_address'], None, 'trader', 0.25, 'trade_seen')
        inserted = execute(
            "INSERT IGNORE INTO trades (signature, wallet_address, mint, symbol, side, token_amount, usd_value, sol_value, source_program, tx_type, confidence, venue, trade_path, route_hops, block_time) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (event['signature'], event['wallet_address'], event['mint'], event.get('symbol'), event['side'], event['token_amount'], event['usd_value'], event['sol_value'], event['source_program'], event['tx_type'], event.get('confidence', 0), event.get('venue'), event.get('trade_path'), event.get('route_hops'), event['block_time']),
        )
        if not inserted:
            continue
        token_seen_at = event['block_time'] or datetime.now(timezone.utc)
        execute(
            """
            INSERT INTO tokens (mint, symbol, name, first_seen_at, mention_count, buy_count, sell_count, total_buy_usd, total_sell_usd, last_seen_at, updated_at, venue, first_source_program)
            VALUES (%s, %s, %s, %s, 1, %s, %s, %s, %s, %s, UTC_TIMESTAMP(), %s, %s)
            ON DUPLICATE KEY UPDATE
                symbol = COALESCE(VALUES(symbol), symbol),
                mention_count = mention_count + 1,
                buy_count = buy_count + VALUES(buy_count),
                sell_count = sell_count + VALUES(sell_count),
                total_buy_usd = total_buy_usd + VALUES(total_buy_usd),
                total_sell_usd = total_sell_usd + VALUES(total_sell_usd),
                unique_buyers = (SELECT COUNT(DISTINCT wallet_address) FROM trades WHERE trades.mint = VALUES(mint) AND side = 'buy'),
                venue = COALESCE(venue, VALUES(venue)),
                first_source_program = COALESCE(first_source_program, VALUES(first_source_program)),
                first_seen_at = LEAST(first_seen_at, VALUES(first_seen_at)),
                last_seen_at = GREATEST(last_seen_at, VALUES(last_seen_at)),
                updated_at = UTC_TIMESTAMP()
            """,
            (event['mint'], event.get('symbol'), event.get('symbol'), token_seen_at, 1 if event['side'] == 'buy' else 0, 1 if event['side'] == 'sell' else 0, event['usd_value'] if event['side'] == 'buy' else 0, event['usd_value'] if event['side'] == 'sell' else 0, token_seen_at, event.get('venue'), event['source_program']),
        )
        maybe_record_deployer(event['mint'], tx, event)
        upsert_wallet_trade(event)
        update_edges_for_wallet(event['wallet_address'], event['mint'], event['block_time'])
        wallet_score = recompute_wallet_score(event['wallet_address'])
        enqueue_wallet_for_scoring(event['wallet_address'])
        launch = update_launch_state(event['mint'], event.get('venue'), event['source_program'], event['side'] == 'buy', event['block_time'])
        if event['side'] == 'buy':
            velocity = token_buy_velocity(event['mint'], event['block_time'])
            clusters = cluster_count_for_token(event['mint'], event['block_time'])
            buyers = token_unique_buyers(event['mint'], event['block_time'])
            priority = compute_alert_priority(event, wallet_score, clusters, velocity, buyers, launch)
            execute(
                "INSERT IGNORE INTO alerts_queue (signature, wallet_address, mint, symbol, side, usd_value, confidence, wallet_score, cluster_count, token_buy_velocity, token_unique_buyers, launch_stage, launch_confidence, venue, priority, reason) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (event['signature'], event['wallet_address'], event['mint'], event.get('symbol'), event['side'], event['usd_value'], event.get('confidence', 0), wallet_score, clusters, velocity, buyers, launch['launch_stage'], launch['launch_confidence'], event.get('venue'), priority, f"buy_conf={event.get('confidence', 0):.2f};normalizer={event.get('normalizer', 'unknown')};path={event.get('trade_path', 'unknown')};venue={event.get('venue', 'unknown')}"),
            )
    mark_processed(sig)


async def enrich_loop() -> None:
    client = EnhancedTxClient()
    while True:
        rows = get_unprocessed_signatures(settings.SIGNATURE_BATCH_SIZE)
        if not rows:
            await asyncio.sleep(settings.ENRICH_WORKER_POLL_SECONDS)
            continue
        signatures = [r['signature'] for r in rows]
        try:
            txs = await client.fetch(signatures)
            tx_by_sig = {tx.get('signature'): tx for tx in txs}
        except Exception as exc:
            logger.exception('enrich fetch failed: %s', exc)
            for sig in signatures:
                release_signature(sig, str(exc))
            await asyncio.sleep(2)
            continue
        for row in rows:
            sig = row['signature']
            tx = tx_by_sig.get(sig)
            if not tx:
                release_signature(sig, 'not found')
                continue
            try:
                await _process_signature(sig, tx)
            except Exception as exc:
                logger.exception('failed processing signature %s: %s', sig, exc)
                release_signature(sig, str(exc))
        await asyncio.sleep(0)


async def scoring_loop() -> None:
    while True:
        wallets = pop_wallets_for_scoring(200)
        if not wallets:
            await asyncio.sleep(settings.SCORING_WORKER_POLL_SECONDS)
            continue
        for wallet in wallets:
            score = recompute_wallet_score(wallet)
            execute('UPDATE alerts_queue SET wallet_score = %s WHERE wallet_address = %s AND sent = FALSE', (score, wallet))
        await asyncio.sleep(0.2)


async def alert_loop() -> None:
    while True:
        rows = await asyncio.to_thread(
            fetch_all,
            "SELECT id, signature, wallet_address, mint, symbol, side, usd_value, confidence, wallet_score, cluster_count, token_buy_velocity, token_unique_buyers, launch_stage, launch_confidence, venue, reason, created_at FROM alerts_queue WHERE sent = FALSE ORDER BY created_at ASC LIMIT %s",
            (settings.MAX_ALERT_ROWS_PER_POLL,),
        )
        if not rows:
            await asyncio.sleep(settings.ALERT_WORKER_POLL_SECONDS)
            continue
        for row in rows:
            dedupe_key = f"alert:{row['wallet_address']}:{row['mint']}:{row['side']}"
            should_send = (
                float(row['usd_value'] or 0) >= settings.MIN_USD_ALERT
                and float(row['confidence'] or 0) >= settings.MIN_ALERT_CONFIDENCE
                and float(row['wallet_score'] or 0) >= settings.MIN_WALLET_SCORE
                and int(row['cluster_count'] or 0) >= settings.MIN_TOKEN_CLUSTER_BUYS
                and int(row['token_buy_velocity'] or 0) >= settings.MIN_TOKEN_BUY_VELOCITY
                and int(row['token_unique_buyers'] or 0) >= settings.MIN_TOKEN_UNIQUE_BUYERS
                and str(row.get('launch_stage') or 'unknown').lower() in settings.alert_allowed_launch_stages
            )
            if already_sent(dedupe_key):
                await asyncio.to_thread(execute, 'UPDATE alerts_queue SET sent = TRUE, sent_at = UTC_TIMESTAMP() WHERE id = %s', (row['id'],))
                continue
            if not should_send:
                await asyncio.to_thread(
                    execute,
                    """
                    UPDATE alerts_queue
                    SET sent = CASE WHEN created_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s SECOND) THEN TRUE ELSE sent END,
                        sent_at = CASE WHEN created_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s SECOND) THEN UTC_TIMESTAMP() ELSE sent_at END,
                        reason = CASE WHEN created_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s SECOND) THEN CONCAT(COALESCE(reason, ''), ';suppressed') ELSE reason END
                    WHERE id = %s
                    """,
                    (settings.ALERT_COOLDOWN_SECONDS, settings.ALERT_COOLDOWN_SECONDS, settings.ALERT_COOLDOWN_SECONDS, row['id']),
                )
                continue
            try:
                await send_trade_alert(row)
            except Exception as exc:
                logger.warning('alert send failed for %s: %s', row['id'], exc)
                await asyncio.to_thread(execute, "UPDATE alerts_queue SET reason = CONCAT(COALESCE(reason, ''), %s) WHERE id = %s", (';send_failed', row['id']))
                continue
            mark_sent(dedupe_key)
            await asyncio.to_thread(execute, 'UPDATE alerts_queue SET sent = TRUE, sent_at = UTC_TIMESTAMP() WHERE id = %s', (row['id'],))
            await asyncio.to_thread(execute, 'INSERT IGNORE INTO alerts_sent (dedupe_key, signature, wallet_address, mint) VALUES (%s, %s, %s, %s)', (dedupe_key, row['signature'], row['wallet_address'], row['mint']))
        await asyncio.sleep(1)


def _count(query: str, params: tuple = ()) -> int:
    row = fetch_one(query, params) or {}
    return int(row.get('c') or 0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    sync_label_book_to_db()
    tasks = [
        asyncio.create_task(enrich_loop(), name='enrich_loop'),
        asyncio.create_task(scoring_loop(), name='scoring_loop'),
        asyncio.create_task(alert_loop(), name='alert_loop'),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title='Solana Insider Tracker Merged API', lifespan=lifespan)


@app.get('/health')
async def health_check():
    return {'status': 'healthy', 'service': 'merged-mysql'}


@app.get('/stats')
def stats():
    return {
        'raw_signatures': _count(f'SELECT COUNT(*) AS c FROM {settings.RAW_DB_NAME}.raw_signatures'),
        'raw_transactions': _count(f'SELECT COUNT(*) AS c FROM {settings.RAW_DB_NAME}.raw_transactions'),
        'wallets': _count('SELECT COUNT(*) AS c FROM wallets'),
        'tokens': _count('SELECT COUNT(*) AS c FROM tokens'),
        'trades': _count('SELECT COUNT(*) AS c FROM trades'),
        'trade_lots': _count('SELECT COUNT(*) AS c FROM trade_lots'),
        'wallet_positions': _count('SELECT COUNT(*) AS c FROM wallet_positions'),
        'wallet_funders': _count('SELECT COUNT(*) AS c FROM wallet_funders'),
        'unknown_programs': _count('SELECT COUNT(*) AS c FROM unknown_programs'),
        'pending_alerts': _count('SELECT COUNT(*) AS c FROM alerts_queue WHERE sent = FALSE'),
    }


@app.get('/watchlist')
def watchlist(limit: int = 25):
    return top_wallets(limit)


@app.get('/recent-trades')
def recent_trades(limit: int = 20):
    return fetch_all(
        'SELECT signature, wallet_address, mint, symbol, side, usd_value, sol_value, confidence, tx_type, venue, block_time FROM trades ORDER BY inserted_at DESC LIMIT %s',
        (limit,),
    )


@app.get('/wallet/{wallet_address}')
def wallet_detail(wallet_address: str):
    wallet = fetch_one('SELECT * FROM wallets WHERE wallet_address = %s', (wallet_address,))
    positions = fetch_all('SELECT mint, symbol, quantity, cost_basis_usd, avg_cost_usd, realized_pnl_usd, last_trade_at FROM wallet_positions WHERE wallet_address = %s ORDER BY updated_at DESC LIMIT 50', (wallet_address,))
    edges = fetch_all('SELECT wallet_a, wallet_b, mint, edge_type, edge_score, last_seen_at FROM wallet_edges WHERE wallet_a = %s OR wallet_b = %s ORDER BY edge_score DESC, last_seen_at DESC LIMIT 50', (wallet_address, wallet_address))
    lots = fetch_all('SELECT mint, symbol, buy_signature, initial_quantity, remaining_quantity, unit_cost_usd, buy_time FROM trade_lots WHERE wallet_address = %s ORDER BY buy_time IS NULL, buy_time DESC, id DESC LIMIT 50', (wallet_address,))
    return {'wallet': wallet, 'positions': positions, 'edges': edges, 'lots': lots}


@app.get('/token/{mint}')
def token_detail(mint: str):
    token = fetch_one('SELECT * FROM tokens WHERE mint = %s', (mint,))
    trades = fetch_all('SELECT wallet_address, side, usd_value, confidence, venue, block_time FROM trades WHERE mint = %s ORDER BY inserted_at DESC LIMIT 50', (mint,))
    launch_signals = fetch_all('SELECT signal_type, signal_value, source, observed_at FROM token_launch_signals WHERE mint = %s ORDER BY observed_at DESC LIMIT 20', (mint,))
    return {'token': token, 'recent_trades': trades, 'launch_signals': launch_signals}


@app.get('/unknown-programs')
def unknown_programs(limit: int = 50):
    return fetch_all('SELECT * FROM unknown_programs ORDER BY last_seen_at DESC LIMIT %s', (limit,))


@app.get('/entities')
def entities(limit: int = 50):
    return fetch_all('SELECT * FROM address_entities ORDER BY confidence DESC, updated_at DESC LIMIT %s', (limit,))
