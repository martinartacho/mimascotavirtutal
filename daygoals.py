from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

import db
import pets

KEY = "needs"


def view(s: Session, pet: db.Pet, user: db.User, v: dict, now: datetime) -> dict | None:
    if user.is_guest or pet.state != "ok" or pet.pause_until is not None:
        return None
    covered = sum(1 for n in v["needs"].values() if n["done"] >= n["target"])
    total = len(v["needs"])
    day = pets.day_start(now)
    row = s.get(db.PetDailyGoal, (pet.id, day, KEY))
    if row is None and covered == total:
        s.add(db.PetDailyGoal(pet_id=pet.id, day=day, key=KEY))
        pets.add_affection(s, pet, pets.CFG["quest_affection"], now)
        pets.log(s, pet, now, "quest", f"Necesidades del día cubiertas. Afecto +{pets.CFG['quest_affection']}.")
        row = True
    return {"covered": covered, "total": total, "done": row is not None,
            "affection": pets.CFG["quest_affection"]}
