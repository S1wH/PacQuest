"""Redis-backed cache with graceful fallbacks (Redis → fakeredis → memory)."""

from __future__ import annotations

import json
import os

DEFAULT_REDIS_URL = "redis://127.0.0.1:6379/0"
PREFIX = "pacquest"


class Cache:
    """Tiny JSON cache on top of Redis.

    If no Redis server is reachable the game still runs: it falls back to an
    in-process fake Redis (when ``fakeredis`` is installed) or a dict.
    """

    def __init__(self, namespace: str = "v1", url: str | None = None):
        self.namespace = namespace
        self.url = url or os.environ.get("PACQUEST_REDIS_URL", DEFAULT_REDIS_URL)
        self.backend = "memory"
        self.client = None
        self._memory: dict[str, str] = {}
        self._connect()

    def _connect(self) -> None:
        try:
            import redis

            client = redis.Redis.from_url(
                self.url, decode_responses=True,
                socket_connect_timeout=0.25, socket_timeout=0.25,
            )
            client.ping()
            self.client = client
            self.backend = "redis"
            return
        except Exception:
            pass
        try:
            import fakeredis

            self.client = fakeredis.FakeRedis(decode_responses=True)
            self.backend = "fakeredis"
        except Exception:
            self.client = None
            self.backend = "memory"

    def _key(self, key: str) -> str:
        return f"{PREFIX}:{self.namespace}:{key}"

    def get_json(self, key: str):
        if self.client is not None:
            try:
                raw = self.client.get(self._key(key))
            except Exception:
                raw = None
            if raw is None:
                return None
            try:
                return json.loads(raw)
            except (TypeError, ValueError):
                return None
        raw = self._memory.get(key)
        return json.loads(raw) if raw is not None else None

    def set_json(self, key: str, value, ttl: int = 3600) -> None:
        raw = json.dumps(value, ensure_ascii=False)
        if self.client is not None:
            try:
                self.client.setex(self._key(key), ttl, raw)
                return
            except Exception:
                pass
        self._memory[key] = raw

    def delete(self, *keys: str) -> None:
        if self.client is not None:
            try:
                self.client.delete(*(self._key(k) for k in keys))
                return
            except Exception:
                pass
        for key in keys:
            self._memory.pop(key, None)

    def flush(self) -> None:
        """Remove every key of this cache namespace."""
        if self.client is not None:
            try:
                for key in self.client.scan_iter(f"{PREFIX}:{self.namespace}:*"):
                    self.client.delete(key)
            except Exception:
                pass
        self._memory.clear()

    def info(self) -> dict:
        return {"backend": self.backend, "namespace": self.namespace, "url": self.url}
