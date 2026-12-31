#cache.py

import json
from typing import Any, Callable
from flask import current_app
from redis.exceptions import RedisError
from ..extensions import redis_client


def _default_ttl() -> int:
    return int(current_app.config.get("CACHE_DEFAULT_TTL", 600))


def cache_get_json(key: str) -> Any | None:
    if redis_client is None:
        return None
    try:
        raw = redis_client.get(key)
        if not raw:
            return None
        return json.loads(raw)
    except (RedisError, ValueError, TypeError):
        return None


def cache_set_json(key: str, value: Any, ttl: int | None = None) -> None:
    if redis_client is None:
        return
    try:
        effective_ttl = _default_ttl() if ttl is None else ttl
        payload = json.dumps(value, default=str)
        if effective_ttl > 0:
            redis_client.setex(key, effective_ttl, payload)
        else:
            redis_client.set(key, payload)
    except (RedisError, TypeError):
        pass


def cache_delete(*keys: str) -> None:
    if redis_client is None or not keys:
        return
    try:
        redis_client.delete(*keys)
    except RedisError:
        pass


def cache_delete_pattern(pattern: str) -> None:
    if redis_client is None:
        return
    try:
        keys = list(redis_client.scan_iter(match=pattern))
        if keys:
            redis_client.delete(*keys)
    except RedisError:
        pass


def get_or_set_json(key: str, loader: Callable[[], Any], ttl: int | None = None) -> Any:
    cached = cache_get_json(key)
    if cached is not None:
        return cached
    data = loader()
    cache_set_json(key, data, ttl=ttl)
    return data