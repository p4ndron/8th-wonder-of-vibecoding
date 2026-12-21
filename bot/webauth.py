"""Перевірка Telegram initData: Mini App доводить, що її відкрив саме цей користувач.

Алгоритм з документації Telegram (core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app):
secret = HMAC_SHA256(key="WebAppData", msg=bot_token)
hash   = HMAC_SHA256(key=secret, msg="key=value\\n…" — усі поля, крім hash, за алфавітом)
"""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

MAX_AGE_SECONDS = 24 * 3600


class InitDataError(Exception):
    pass


def validate_init_data(init_data: str, bot_token: str, max_age: int = MAX_AGE_SECONDS) -> dict:
    """Повертає Telegram-користувача ({"id": …, "first_name": …}) або кидає InitDataError."""
    if not init_data:
        raise InitDataError("empty initData")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received = pairs.pop("hash", None)
    if not received:
        raise InitDataError("no hash")
    check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise InitDataError("bad hash")
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        raise InitDataError("bad auth_date")
    if max_age and time.time() - auth_date > max_age:
        raise InitDataError("initData expired")
    try:
        user = json.loads(pairs.get("user", ""))
    except ValueError:
        raise InitDataError("no user")
    if not isinstance(user, dict) or "id" not in user:
        raise InitDataError("no user")
    return user
