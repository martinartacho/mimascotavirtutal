from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

import db
import mailer as mailer_mod
import pets

log = logging.getLogger("mascotas2.reminders")

SEEN_RECENTLY = timedelta(hours=6)
EVERY_SECONDS = 900


def scan(s: Session, now: datetime, real_now: datetime, mailer, base_url: str) -> int:
    """One email per neglect episode, between 48 and 72 hours without some care (before the pet falls ill)."""
    rows = s.execute(
        select(db.Pet, db.User).join(db.User, db.User.id == db.Pet.user_id).where(
            db.Pet.state == "ok", db.Pet.frozen.is_(False), db.Pet.pause_until.is_(None),
            db.User.is_system.is_(False), db.User.mail_reminders.is_(True), db.User.email_verified_at.is_not(None))
    ).all()
    sent = 0
    for pet, user in rows:
        if user.last_seen_at is not None and real_now - user.last_seen_at < SEEN_RECENTLY:
            continue
        oldest = min(pets._last_care(s, pet, n) for n in pets.NEEDS)
        idle = now - oldest
        if not pets.VERY_LATE <= idle < pets.NEGLECT_ILL:
            continue
        claimed = s.execute(update(db.Pet).where(db.Pet.id == pet.id, (db.Pet.reminded_at.is_(None)) | (db.Pet.reminded_at < oldest)).values(reminded_at=now)).rowcount
        s.commit()
        if not claimed:
            continue
        subject, body = mailer_mod.compose("late", user.lang, base_url + "/", name=pet.name)
        mailer(user.email, subject, body)
        sent += 1
    return sent


ADOPT_AFTER = timedelta(hours=24)
ADOPT_AGAIN = timedelta(days=3)
ADOPT_MAX = 2
ADOPT_GIVE_UP = timedelta(days=14)


def scan_adopt(s: Session, now: datetime, real_now: datetime, mailer, base_url: str) -> int:
    """Up to two emails to a verified player who still has no pet: after 24 hours, and again 3 days later."""
    has_pet = select(db.Pet.id).where(db.Pet.user_id == db.User.id).exists()
    rows = s.scalars(select(db.User).where(
        ~has_pet, db.User.is_system.is_(False), db.User.mail_reminders.is_(True), db.User.email_verified_at.is_not(None),
        db.User.adopt_reminders < ADOPT_MAX, db.User.created_at <= now - ADOPT_AFTER, db.User.created_at > now - ADOPT_GIVE_UP)).all()
    sent = 0
    for user in rows:
        if user.last_seen_at is not None and real_now - user.last_seen_at < SEEN_RECENTLY:
            continue
        if user.adopt_reminders and now - user.adopt_reminded_at < ADOPT_AGAIN:
            continue
        done = user.adopt_reminders
        claimed = s.execute(update(db.User).where(db.User.id == user.id, db.User.adopt_reminders == done).values(adopt_reminders=done + 1, adopt_reminded_at=now)).rowcount
        s.commit()
        if not claimed:
            continue
        subject, body = mailer_mod.compose("adopt", user.lang, base_url + "/")
        mailer(user.email, subject, body)
        sent += 1
    return sent


GUEST_IDLE = timedelta(days=14)
ACTIVITY_KEEP = timedelta(days=90)


def purge_guests(s: Session, now: datetime) -> int:
    """Guest accounts nobody has opened for two weeks disappear together with their pet."""
    ids = s.scalars(select(db.User.id).where(db.User.is_guest.is_(True), func.coalesce(db.User.last_seen_at, db.User.created_at) < now - GUEST_IDLE)).all()
    for uid in ids:
        s.delete(s.get(db.User, uid))
    s.commit()
    return len(ids)


def purge_activity(s: Session, now: datetime) -> int:
    """The activity log keeps 90 days; older rows go in small batches so the table is never locked for long."""
    total = 0
    while True:
        ids = s.scalars(select(db.ActivityLog.id).where(db.ActivityLog.at < now - ACTIVITY_KEEP).limit(5000)).all()
        if not ids:
            return total
        s.execute(delete(db.ActivityLog).where(db.ActivityLog.id.in_(ids)))
        s.commit()
        total += len(ids)


def start(session_factory, mailer, base_url: str, offset_hours) -> threading.Thread:
    from datetime import timezone

    def loop() -> None:
        while True:
            time.sleep(EVERY_SECONDS)
            try:
                with session_factory() as s:
                    real = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
                    now = real + timedelta(hours=offset_hours(s))
                    scan(s, now, real, mailer, base_url)
                    scan_adopt(s, now, real, mailer, base_url)
                    purge_guests(s, now)
                    purge_activity(s, now)
            except Exception:
                log.exception("reminder scan failed")

    t = threading.Thread(target=loop, daemon=True, name="reminders")
    t.start()
    return t
