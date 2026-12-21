from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import select, update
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


def start(session_factory, mailer, base_url: str, offset_hours) -> threading.Thread:
    from datetime import timezone

    def loop() -> None:
        while True:
            time.sleep(EVERY_SECONDS)
            try:
                with session_factory() as s:
                    real = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
                    scan(s, real + timedelta(hours=offset_hours(s)), real, mailer, base_url)
            except Exception:
                log.exception("reminder scan failed")

    t = threading.Thread(target=loop, daemon=True, name="reminders")
    t.start()
    return t
