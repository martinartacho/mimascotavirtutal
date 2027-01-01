from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

import db

MEASURED = ("physio", "safety")
KEEP_PER_DAY = 0.9
ALARM_BELOW = {"physio": 50, "safety": 40}
NEED_SCORE = {"ok": 100, "mid": 70, "low": 40, "late": 0, "over": 50}


def target(floor: str, v: dict) -> float:
    if floor == "physio":
        needs = v["needs"].values()
        return sum(NEED_SCORE.get(n["colour"], 0) for n in needs) / max(1, len(v["needs"]))
    return (40 if v["state"] == "ok" and not v["illness"] else 0) + (40 if v["vaccinated"] else 0) + (20 if v["worn"] else 0)


def levels(s: Session, pet: db.Pet, v: dict, now: datetime) -> dict:
    frozen = pet.state not in ("ok", "ill") or pet.pause_until is not None
    out = {}
    for floor in MEASURED:
        row = s.get(db.PetFloor, (pet.id, floor))
        goal = target(floor, v)
        if row is None:
            row = db.PetFloor(pet_id=pet.id, floor=floor, level=goal, updated_at=now)
            s.add(row)
        elif frozen:
            row.updated_at = now
        elif now > row.updated_at:
            keep = KEEP_PER_DAY ** ((now - row.updated_at).total_seconds() / 86400)
            row.level = row.level * keep + goal * (1 - keep)
            row.updated_at = now
        out[floor] = round(row.level)
    out["alarm"] = [] if frozen else [f for f in MEASURED if out[f] < ALARM_BELOW[f]]
    return out
