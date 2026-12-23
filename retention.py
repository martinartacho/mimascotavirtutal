"""Return rates per signup week, read from what the game already stores (usage_day, pets, acts)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import db
import usage

DAYS = (1, 3, 7, 14)
WEEKS = 12
CARE_DAYS = 3


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _cohorts(users: list[tuple[int, date]], seen: dict[int, set[date]], adopted: set[int], cared: set[int], today: date) -> list[dict]:
    weeks: dict[date, list[tuple[int, date]]] = {}
    for uid, born in users:
        weeks.setdefault(_monday(born), []).append((uid, born))
    rows = []
    for monday in sorted(weeks, reverse=True)[:WEEKS]:
        members = weeks[monday]
        back = {}
        for n in DAYS:
            eligible = [(u, b) for u, b in members if b + timedelta(days=n) <= today]
            back[str(n)] = {"back": sum(1 for u, b in eligible if b + timedelta(days=n) in seen.get(u, set())), "of": len(eligible)}
        rows.append({"week": monday.isoformat(), "users": len(members), "back": back,
                     "adopted": sum(1 for u, _ in members if u in adopted), "cared": sum(1 for u, _ in members if u in cared)})
    return rows


def report(s: Session, now: datetime) -> dict:
    today = usage.madrid_day(now)
    q = select(db.User.id, db.User.created_at, db.User.is_guest, db.User.was_guest).where(db.User.is_admin.is_(False), db.User.is_system.is_(False), db.User.is_tester.is_(False))
    people = s.execute(q).all()
    ids = [p[0] for p in people]
    seen: dict[int, set[date]] = {}
    adopted: set[int] = set()
    cared: set[int] = set()
    if ids:
        for uid, day in s.execute(select(db.UsageDay.user_id, db.UsageDay.day).where(db.UsageDay.user_id.in_(ids))).all():
            seen.setdefault(uid, set()).add(day)
        adopted = set(s.scalars(select(db.Pet.user_id).where(db.Pet.user_id.in_(ids)).distinct()).all())
        care: dict[int, set[date]] = {}
        for uid, at in s.execute(select(db.Pet.user_id, db.Act.at).join(db.Act, db.Act.pet_id == db.Pet.id).where(db.Pet.user_id.in_(ids), db.Act.excess.is_(False))).all():
            care.setdefault(uid, set()).add(at.date())
        cared = {u for u, d in care.items() if len(d) >= CARE_DAYS}
    accounts = [(uid, usage.madrid_day(born)) for uid, born, guest, was in people if not guest and not was]
    guests = [(uid, usage.madrid_day(born)) for uid, born, guest, was in people if guest or was]
    converted = sum(1 for _, _, guest, was in people if was and not guest)
    return {"accounts": _cohorts(accounts, seen, adopted, cared, today), "guests": _cohorts(guests, seen, adopted, cared, today),
            "guests_total": len(guests), "guests_converted": converted, "care_days": CARE_DAYS, "today": today.isoformat()}
