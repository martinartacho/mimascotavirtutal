from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

import db
import floors
import pets

FLOOR = "social"


def award(s: Session, pet: db.Pet, what: str, amount: int, now: datetime) -> int:
    if amount <= 0 or pet.state != "ok" or pet.pause_until is not None:
        return 0
    if floors.base_alarm(s, pet, now):
        pets.log(s, pet, now, "social", f"{what}. Sin puntos: la base de la pirámide está en alarma.")
        return 0
    day = pets.day_start(now)
    used = s.get(db.PetDayPoints, (pet.id, day, FLOOR)) or db.PetDayPoints(pet_id=pet.id, day=day, floor=FLOOR, points=0)
    give = min(amount, pets.CFG["social_daily_max"] - used.points)
    if give <= 0:
        return 0
    used.points += give
    s.add(used)
    entry = s.get(db.PetPoints, (pet.id, FLOOR)) or db.PetPoints(pet_id=pet.id, floor=FLOOR, points=0)
    entry.points += give
    s.add(entry)
    pets.log(s, pet, now, "social", f"{what}. {floors.NAME[FLOOR]} +{give}.")
    return give
