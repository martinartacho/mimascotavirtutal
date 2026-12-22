from __future__ import annotations

import ipaddress
import os
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18",
    "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32",
)]


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "?"
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if any(peer_ip in n for n in CLOUDFLARE):
        try:
            return str(ipaddress.ip_address(request.headers.get("cf-connecting-ip", "").strip()))
        except ValueError:
            return peer
    return peer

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
