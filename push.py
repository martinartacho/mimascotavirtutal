from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from datetime import timedelta
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

import db

log = logging.getLogger("mascotas2")

PUSH_HOSTS = ("fcm.googleapis.com", "android.googleapis.com", "push.services.mozilla.com", "push.apple.com", "notify.windows.com")
MAX_PER_USER = 5
ACTIVE_SKIP = timedelta(seconds=30)
_factory: sessionmaker | None = None


class PushError(ValueError):
    pass


def configure(factory: sessionmaker) -> None:
    global _factory
    _factory = factory


def config() -> dict[str, str] | None:
    private, public, sub = os.environ.get("MASCOTAS2_VAPID_PRIVATE"), os.environ.get("MASCOTAS2_VAPID_PUBLIC"), os.environ.get("MASCOTAS2_VAPID_SUB")
    return {"private": private, "public": public, "sub": sub} if private and public and sub else None


def endpoint_hash(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()


def check_endpoint(endpoint: str) -> None:
    """The server posts to this address, so only the known browser push services are accepted."""
    parts = urlparse(endpoint)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or len(endpoint) > 1000 or not any(host == h or host.endswith("." + h) for h in PUSH_HOSTS):
        raise PushError("este navegador no es compatible con los avisos")


def subscribe(s: Session, user_id: int, endpoint: str, p256dh: str, auth: str, agent: str = "") -> None:
    check_endpoint(endpoint)
    if not (10 <= len(p256dh) <= 120 and 10 <= len(auth) <= 40):
        raise PushError("suscripción no válida")
    digest = endpoint_hash(endpoint)
    row = s.scalar(select(db.PushSub).where(db.PushSub.endpoint_hash == digest))
    if row is None:
        mine = s.scalars(select(db.PushSub).where(db.PushSub.user_id == user_id).order_by(db.PushSub.id)).all()
        for old in mine[: max(0, len(mine) - MAX_PER_USER + 1)]:
            s.delete(old)
        row = db.PushSub(endpoint_hash=digest)
        s.add(row)
    row.user_id, row.endpoint, row.p256dh, row.auth, row.agent = user_id, endpoint, p256dh, auth, agent[:120]


def unsubscribe(s: Session, user_id: int, endpoint: str) -> None:
    row = s.scalar(select(db.PushSub).where(db.PushSub.endpoint_hash == endpoint_hash(endpoint), db.PushSub.user_id == user_id))
    if row is not None:
        s.delete(row)


def count(s: Session, user_id: int) -> int:
    return len(s.scalars(select(db.PushSub.id).where(db.PushSub.user_id == user_id)).all())


def _deliver(user_id: int, payload: dict, force: bool = False) -> None:
    cfg = config()
    if cfg is None or _factory is None:
        return
    from datetime import datetime, timezone

    from pywebpush import WebPushException, webpush

    with _factory() as s:
        user = s.get(db.User, user_id)
        if not force and user is not None and user.last_seen_at is not None and _game_now(s) - user.last_seen_at < ACTIVE_SKIP:
            return
        for row in s.scalars(select(db.PushSub).where(db.PushSub.user_id == user_id)).all():
            try:
                webpush(subscription_info={"endpoint": row.endpoint, "keys": {"p256dh": row.p256dh, "auth": row.auth}}, data=json.dumps(payload, ensure_ascii=False),
                        vapid_private_key=cfg["private"], vapid_claims={"sub": cfg["sub"]}, ttl=3600, timeout=10)
            except WebPushException as e:
                code = getattr(getattr(e, "response", None), "status_code", None)
                if code in (404, 410):
                    s.delete(row)
                else:
                    log.warning("push failed (%s)", code)
            except Exception as e:  # noqa: BLE001
                log.warning("push failed: %s", type(e).__name__)
        s.commit()


def _game_now(s) -> "datetime":
    from datetime import datetime, timedelta, timezone

    row = s.get(db.Kv, "clock_offset_h")
    return datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=float(row.value) if row else 0.0)


def send(user_id: int, kind: str, text: str, force: bool = False) -> None:
    if config() is None or _factory is None:
        return
    threading.Thread(target=_deliver, args=(user_id, {"title": "Mascotas", "body": text, "tag": kind, "url": "/"}, force), daemon=True).start()
