"""VoonUp — проверка подписи initData из Telegram Mini App."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from config import INITDATA_TTL


class InitDataError(Exception):
    pass


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def validate(init_data: str, bot_token: str, ttl: int = INITDATA_TTL) -> dict:
    """Проверяет initData и возвращает разобранные поля (включая user).

    Алгоритм из документации Telegram: hash = HMAC_SHA256(data_check_string, secret).
    """
    if not init_data:
        raise InitDataError("empty initData")
    if not bot_token:
        raise InitDataError("no bot token")

    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", "")
    if not received_hash:
        raise InitDataError("no hash")

    data_check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = _secret_key(bot_token)
    calc = hmac.new(secret, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calc, received_hash):
        raise InitDataError("bad signature")

    auth_date = int(pairs.get("auth_date", "0") or 0)
    if ttl > 0 and auth_date and time.time() - auth_date > ttl:
        raise InitDataError("expired")

    user = {}
    if pairs.get("user"):
        try:
            user = json.loads(pairs["user"])
        except json.JSONDecodeError as exc:
            raise InitDataError("bad user json") from exc

    return {
        "user": user,
        "auth_date": auth_date,
        "query_id": pairs.get("query_id", ""),
        "start_param": pairs.get("start_param", ""),
    }
