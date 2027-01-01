from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

import db
import floors
import pets


def give(s: Session, pet: db.Pet, floor: str, what: str, amount: int, now: datetime, capped: bool = True) -> int:
    if amount <= 0 or pet.state != "ok" or pet.pause_until is not None:
        return 0
    if floors.base_alarm(s, pet, now):
        pets.log(s, pet, now, floor, f"{what}. Sin puntos: la base de la pirámide está en alarma.")
        return 0
    give_now = amount
    if capped:
        day = pets.day_start(now)
        used = s.get(db.PetDayPoints, (pet.id, day, floor)) or db.PetDayPoints(pet_id=pet.id, day=day, floor=floor, points=0)
        give_now = min(amount, pets.CFG[f"{floor}_daily_max"] - used.points)
        if give_now <= 0:
            return 0
        used.points += give_now
        s.add(used)
    entry = s.get(db.PetPoints, (pet.id, floor)) or db.PetPoints(pet_id=pet.id, floor=floor, points=0)
    entry.points += give_now
    s.add(entry)
    pets.log(s, pet, now, floor, f"{what}. {floors.NAME[floor]} +{give_now}.")
    return give_now
