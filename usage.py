"""Time with the game in view, per player and day. Used for wellbeing: a soft notice for the player and a table for the administration."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import db
import pets

SESSION_GAP_S = 30 * 60
TICK_CAP_S = 30
MIN_STEP_S = 5


def madrid_day(at: datetime) -> date:
    return at.replace(tzinfo=timezone.utc).astimezone(pets.GAME_TZ).date()


def today_row(s: Session, user_id: int, now: datetime) -> db.UsageDay | None:
    return s.scalar(select(db.UsageDay).where(db.UsageDay.user_id == user_id, db.UsageDay.day == madrid_day(now)))


def touch(s: Session, user_id: int, now: datetime) -> None:
    """Called on every authenticated request. The page asks every 15 s while it is on screen, so the gaps are the time in view."""
    row = today_row(s, user_id, now)
    if row is None:
        s.add(db.UsageDay(user_id=user_id, day=madrid_day(now), visible_s=0, sessions=1, first_at=now, last_at=now, longest_s=0, cur_visible_s=0, warned=False))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
        return
    gap = (now - row.last_at).total_seconds()
    if gap < MIN_STEP_S:
        return
    if gap > SESSION_GAP_S:
        row.sessions += 1
        row.cur_visible_s = 0
    else:
        step = min(gap, TICK_CAP_S)
        row.visible_s += int(step)
        row.cur_visible_s += int(step)
        row.longest_s = max(row.longest_s, row.cur_visible_s)
    row.last_at = now
    s.commit()


def notice_due(s: Session, user_id: int, now: datetime) -> bool:
    limit = pets.CFG["usage_notice_min"]
    row = today_row(s, user_id, now)
    return bool(limit and row is not None and not row.warned and row.visible_s >= limit * 60)


def ack(s: Session, user_id: int, now: datetime) -> None:
    row = today_row(s, user_id, now)
    if row is not None:
        row.warned = True


def report(s: Session, now: datetime) -> list[dict]:
    today = madrid_day(now)
    since = today - timedelta(days=13)
    alert_s = pets.CFG["usage_alert_min"] * 60
    aliases = {u.id: u.alias for u in s.scalars(select(db.User).where(db.User.is_system.is_(False))).all()}
    by_user: dict[int, dict[date, db.UsageDay]] = {}
    for r in s.scalars(select(db.UsageDay).where(db.UsageDay.day >= since, db.UsageDay.user_id.is_not(None))).all():
        by_user.setdefault(r.user_id, {})[r.day] = r
    out = []
    for uid, days in by_user.items():
        if uid not in aliases:
            continue
        last7 = [days[today - timedelta(days=i)].visible_s for i in range(7) if (today - timedelta(days=i)) in days]
        streak = 0
        while alert_s and days.get(today - timedelta(days=streak)) is not None and days[today - timedelta(days=streak)].visible_s >= alert_s:
            streak += 1
        t = days.get(today)
        out.append({"alias": aliases[uid], "today_min": round(t.visible_s / 60) if t else 0, "avg7_min": round(sum(last7) / 7 / 60), "sessions_today": t.sessions if t else 0,
                    "longest_today_min": round(t.longest_s / 60) if t else 0, "streak": streak,
                    "flag": bool(alert_s and streak >= pets.CFG["usage_alert_days"])})
    out.sort(key=lambda u: -u["avg7_min"])
    return out
