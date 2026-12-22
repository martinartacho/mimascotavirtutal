from __future__ import annotations

import os
import threading
import time
from collections import deque

from fastapi import HTTPException

_hits: dict[str, deque] = {}
_lock = threading.Lock()


def enabled() -> bool:
    return os.environ.get("MASCOTAS2_RATELIMIT", "1") == "1"


def _prune(key: str, window: int, now: float) -> deque:
    q = _hits.setdefault(key, deque())
    while q and q[0] <= now - window:
        q.popleft()
    return q


def check(key: str, limit: int, window: int) -> None:
    if not enabled():
        return
    now = time.monotonic()
    with _lock:
        if len(_hits) > 10000:
            for k in [k for k, q in _hits.items() if not q or q[-1] <= now - 3600]:
                del _hits[k]
        q = _prune(key, window, now)
        if len(q) >= limit:
            raise HTTPException(429, "demasiados intentos, espera unos minutos")


def hit(key: str, window: int) -> None:
    if not enabled():
        return
    now = time.monotonic()
    with _lock:
        _prune(key, window, now).append(now)


def reset(key: str) -> None:
    with _lock:
        _hits.pop(key, None)


def clear() -> None:
    with _lock:
        _hits.clear()
