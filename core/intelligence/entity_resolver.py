
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from core.config.settings import settings
from core.db.postgres import execute, fetch_one


def sync_label_book_to_db() -> int:
    if not settings.ENABLE_ENTITY_SYNC:
        return 0
    path = Path(settings.LABEL_BOOK_PATH)
    if not path.exists():
        return 0
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return 0
    count = 0
    for address, meta in data.items():
        if not isinstance(meta, dict):
            continue
        execute(
            """
            INSERT INTO address_entities (address, label, entity_type, confidence, source, notes, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, UTC_TIMESTAMP())
            ON DUPLICATE KEY UPDATE
                label = VALUES(label),
                entity_type = VALUES(entity_type),
                confidence = GREATEST(confidence, VALUES(confidence)),
                source = VALUES(source),
                notes = COALESCE(VALUES(notes), notes),
                updated_at = UTC_TIMESTAMP()
            """,
            (address, meta.get('label'), meta.get('type'), float(meta.get('confidence') or 0), 'label_book', meta.get('notes')),
        )
        count += 1
    return count


def get_entity(address: str) -> Optional[dict]:
    if not address:
        return None
    return fetch_one('SELECT * FROM address_entities WHERE address = %s', (address,))


def touch_wallet_entity(wallet_address: str, label: str | None, entity_type: str | None, confidence: float, source: str) -> None:
    if not wallet_address:
        return
    execute(
        """
        INSERT INTO address_entities (address, label, entity_type, confidence, source, updated_at)
        VALUES (%s, %s, %s, %s, %s, UTC_TIMESTAMP())
        ON DUPLICATE KEY UPDATE
            label = COALESCE(label, VALUES(label)),
            entity_type = COALESCE(entity_type, VALUES(entity_type)),
            confidence = GREATEST(confidence, VALUES(confidence)),
            source = COALESCE(source, VALUES(source)),
            updated_at = UTC_TIMESTAMP()
        """,
        (wallet_address, label, entity_type, confidence, source),
    )
    execute(
        """
        UPDATE wallets w
        LEFT JOIN address_entities ae ON ae.address = %s
        LEFT JOIN wallet_funders wf ON wf.wallet_address = %s
        SET w.label = COALESCE(w.label, COALESCE(%s, ae.label)),
            w.entity_type = COALESCE(w.entity_type, COALESCE(%s, ae.entity_type)),
            w.entity_quality = GREATEST(COALESCE(w.entity_quality, 0), COALESCE(%s, ae.confidence, 0)),
            w.funder_wallet = COALESCE(w.funder_wallet, wf.funder_wallet),
            w.funder_type = COALESCE(w.funder_type, wf.source),
            w.updated_at = UTC_TIMESTAMP()
        WHERE w.wallet_address = %s
        """,
        (wallet_address, wallet_address, label, entity_type, confidence, wallet_address),
    )


def sync_wallet_metadata(wallet_address: str) -> None:
    if not wallet_address:
        return
    execute(
        """
        UPDATE wallets w
        LEFT JOIN address_entities ae ON ae.address = %s
        LEFT JOIN wallet_funders wf ON wf.wallet_address = %s
        SET w.label = COALESCE(w.label, ae.label),
            w.entity_type = COALESCE(w.entity_type, ae.entity_type),
            w.entity_quality = GREATEST(COALESCE(w.entity_quality, 0), COALESCE(ae.confidence, 0)),
            w.funder_wallet = COALESCE(w.funder_wallet, wf.funder_wallet),
            w.funder_type = COALESCE(w.funder_type, wf.source),
            w.updated_at = UTC_TIMESTAMP()
        WHERE w.wallet_address = %s
        """,
        (wallet_address, wallet_address, wallet_address),
    )
