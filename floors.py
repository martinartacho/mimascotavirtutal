from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

import db
import pets

FLOORS = ("bio", "emo", "social", "train", "mind")
DAILY = ("bio", "emo")
NAME = {"bio": "Necesidades biológicas", "emo": "Necesidades emocionales", "social": "Necesidades sociales",
        "train": "Entrenamiento amable", "mind": "Retos mentales"}
POINTS_FULL = 20
KEEP = 0.9
PEAK_FALL = 1
WARN_BELOW = 70
ALARM_BELOW = 50
HISTORY_DAYS = 30
DAY = timedelta(days=1)


def health(pet: db.Pet, now: datetime) -> int:
    return (15 if pet.state == "ok" and not pet.illness else 0) + (15 if pets.vaccinated(pet, now) else 0)


def needs_score(acts: list[db.Act], species: str) -> float:
    covered = sum(1 for n in pets.NEEDS if sum(1 for a in acts if a.need == n and not a.excess) >= pets.TARGETS[species][n])
    return 70 * covered / len(pets.NEEDS)


def advance(s: Session, pet: db.Pet, now: datetime) -> dict[str, db.PetFloor]:
    today = pets.day_start(now)
    measured_from = max(pet.born_at, pet.baseline_at, pet.ladder_reset_at)
    first_day = max(pets.day_start(measured_from) + DAY, today - HISTORY_DAYS * DAY)
    frozen = pet.state not in ("ok", "ill") or pet.pause_until is not None
    rows = {}
    for f in DAILY:
        row = s.get(db.PetFloor, (pet.id, f))
        if row is None:
            row = db.PetFloor(pet_id=pet.id, floor=f, level=100, peak=100, next_day=first_day)
            s.add(row)
        rows[f] = row
    if frozen:
        for row in rows.values():
            row.next_day = today
        return rows
    start = max(min(r.next_day for r in rows.values()), first_day)
    if start >= today:
        for row in rows.values():
            row.next_day = max(row.next_day, first_day) if row.next_day < today else row.next_day
        return rows
    by_day = defaultdict(list)
    for a in s.scalars(select(db.Act).where(db.Act.pet_id == pet.id, db.Act.at >= start, db.Act.at < today)).all():
        by_day[pets.day_start(a.at)].append(a)
    h, aff = health(pet, now), pets.affection_now(s, pet, now)
    for f, row in rows.items():
        d = max(row.next_day, first_day)
        while d < today:
            score = needs_score(by_day.get(d, []), pet.species) + h if f == "bio" else aff
            row.level = row.level * KEEP + score * (1 - KEEP)
            row.peak = max(row.level, row.peak - PEAK_FALL)
            d += DAY
        row.next_day = today
    return rows


def base_alarm(s: Session, pet: db.Pet, now: datetime) -> bool:
    return advance(s, pet, now)["bio"].level < ALARM_BELOW


def view(s: Session, pet: db.Pet, points: dict[str, int], now: datetime) -> dict:
    rows = advance(s, pet, now)
    frozen = pet.state not in ("ok", "ill") or pet.pause_until is not None
    out, below = [], 100.0
    for f in FLOORS:
        if f in DAILY:
            own, reached = rows[f].level, rows[f].peak
        else:
            own = reached = min(100.0, 100.0 * points.get(f, 0) / POINTS_FULL)
        held = min(own, below)
        below = held
        out.append({"key": f, "own": round(own), "reached": round(max(reached, held)), "held": round(held), "points": points.get(f, 0)})
    bad = [] if frozen else [x["key"] for x in out if x["key"] in DAILY and x["own"] < ALARM_BELOW]
    low = [] if frozen else [x["key"] for x in out if x["key"] in DAILY and ALARM_BELOW <= x["own"] < WARN_BELOW]
    return {"floors": out, "alarm": bad, "warn": low, "full": POINTS_FULL}
