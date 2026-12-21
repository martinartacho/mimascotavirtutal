from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

import db
import i18n

KEEP = 60


def send(s: Session, user_id: int, kind: str, text: str, at: datetime, force_push: bool = False) -> None:
    if s.scalar(select(db.User.is_system).where(db.User.id == user_id)):
        return
    s.add(db.Notification(user_id=user_id, kind=kind, text=text[:200], at=at))
    s.flush()
    import push

    push.send(user_id, kind, i18n.tr(text[:200], s.scalar(select(db.User.lang).where(db.User.id == user_id))), force_push)
    old = s.scalars(select(db.Notification.id).where(db.Notification.user_id == user_id).order_by(db.Notification.id.desc()).offset(KEEP)).all()
    if old:
        s.execute(delete(db.Notification).where(db.Notification.id.in_(old)))


def unread(s: Session, user_id: int) -> int:
    return s.scalar(select(func.count()).select_from(db.Notification).where(db.Notification.user_id == user_id, db.Notification.read_at.is_(None)))


def listing(s: Session, user_id: int) -> list[dict]:
    rows = s.scalars(select(db.Notification).where(db.Notification.user_id == user_id).order_by(db.Notification.id.desc()).limit(KEEP)).all()
    return [{"id": n.id, "kind": n.kind, "text": n.text, "at": n.at.isoformat(sep=" "), "read": n.read_at is not None} for n in rows]


def mark_read(s: Session, user_id: int, now: datetime) -> None:
    s.execute(update(db.Notification).where(db.Notification.user_id == user_id, db.Notification.read_at.is_(None)).values(read_at=now))
