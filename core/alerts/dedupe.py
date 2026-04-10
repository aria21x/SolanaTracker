
from core.db.redis import _get_client
from core.config.settings import settings


def already_sent(key: str) -> bool:
    return bool(_get_client().get(key))


def mark_sent(key: str) -> None:
    _get_client().setex(key, int(settings.ALERT_COOLDOWN_SECONDS), '1')
