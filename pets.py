from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import db

NEEDS = ("food", "water", "clean", "move")
SPECIES = {"cat": "gato", "dog": "perro", "rabbit": "conejo"}
TARGETS = {
    "cat": {"food": 1, "water": 1, "clean": 1, "move": 1},
    "dog": {"food": 1, "water": 1, "clean": 2, "move": 2},
    "rabbit": {"food": 1, "water": 1, "clean": 1, "move": 1},
}
NEED_ILLNESS = {"food": "indigestion", "water": "indigestion", "clean": "irritation", "move": "strain"}
ILLNESS_NAME = {"indigestion": "empacho", "irritation": "irritación", "strain": "sobreesfuerzo", "neglect": "descuido"}

ADULT_DAYS = 7
AGES = {"cria": 0, "joven": 3, "adulto": ADULT_DAYS}
AGE_NAME = {"cria": "Cría", "joven": "Joven", "adulto": "Adulto"}
SEX_NAME = {"f": "hembra", "m": "macho"}
SPECIES_TEXT = {
    "cat": "Independiente y limpio. Necesita comer, beber, limpiar y moverse una vez cada 24 horas.",
    "dog": "Cariñoso y activo. Come y bebe una vez al día, pero necesita limpieza y ejercicio dos veces cada 24 horas.",
    "rabbit": "Tranquilo y delicado. Necesita comer, beber, limpiar y moverse una vez cada 24 horas.",
}

WINDOW = timedelta(hours=24)
LATE = timedelta(hours=24)
VERY_LATE = timedelta(hours=48)
NEGLECT_ILL = timedelta(hours=72)
NEGLECT_CLINIC = timedelta(hours=96)
CLINIC_TO_SHELTER = timedelta(days=7)
SHELTER_TO_LOST = timedelta(days=14)

TREAT_COST = 3
CLINIC_BASE, CLINIC_PER_DAY = 5, 3
SHELTER_BASE, SHELTER_PER_DAY = 15, 3
OVERDRAFT = 20


class GameError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def _last_care(s: Session, pet: db.Pet, need: str) -> datetime:
    last = s.scalar(select(db.Act.at).where(db.Act.pet_id == pet.id, db.Act.need == need, db.Act.excess.is_(False)).order_by(db.Act.at.desc()).limit(1))
    return max(last, pet.baseline_at) if last else pet.baseline_at


def tick(s: Session, pet: db.Pet, now: datetime) -> None:
    """Consequences of neglect and of time spent in the clinic or the shelter, applied when the pet is looked at."""
    if pet.state in ("ok", "ill"):
        oldest = min(_last_care(s, pet, n) for n in NEEDS)
        idle = now - oldest
        if idle >= NEGLECT_ILL and pet.state == "ok":
            pet.state, pet.illness, pet.state_since = "ill", "neglect", oldest + NEGLECT_ILL
        if idle >= NEGLECT_CLINIC:
            pet.state, pet.state_since = "clinic", oldest + NEGLECT_CLINIC
    if pet.state == "clinic" and now >= pet.state_since + CLINIC_TO_SHELTER:
        pet.state, pet.state_since = "shelter", pet.state_since + CLINIC_TO_SHELTER
    if pet.state == "shelter" and now >= pet.state_since + SHELTER_TO_LOST:
        pet.state, pet.state_since = "lost", pet.state_since + SHELTER_TO_LOST


def _spend(user: db.User, cost: int) -> None:
    if user.ratos - cost < -OVERDRAFT:
        raise GameError(f"No tienes ratos suficientes: cuesta {cost} y tienes {user.ratos}.")
    user.ratos -= cost


def clinic_cost(pet: db.Pet, now: datetime) -> int:
    return CLINIC_BASE + CLINIC_PER_DAY * ((now - pet.state_since).days if pet.state == "clinic" else 0)


def shelter_cost(pet: db.Pet, now: datetime) -> int:
    return SHELTER_BASE + SHELTER_PER_DAY * ((now - pet.state_since).days if pet.state == "shelter" else 0)


def stage_of(age_days: int) -> str:
    return "adulto" if age_days >= ADULT_DAYS else "joven" if age_days >= AGES["joven"] else "cria"


def view(s: Session, pet: db.Pet, now: datetime) -> dict:
    tick(s, pet, now)
    age = (now - pet.born_at).days
    since = now - WINDOW
    acts = s.scalars(select(db.Act).where(db.Act.pet_id == pet.id, db.Act.at > since)).all()
    needs = {}
    for n in NEEDS:
        target = TARGETS[pet.species][n]
        done = sum(1 for a in acts if a.need == n and not a.excess)
        over = any(a.need == n and a.excess for a in acts)
        idle = now - _last_care(s, pet, n)
        colour = "over" if over else "ok" if done >= target else "late" if idle >= VERY_LATE else "low" if idle >= LATE else "mid"
        needs[n] = {"target": target, "done": min(done, target), "colour": colour}
    return {
        "id": pet.id, "name": pet.name, "species": pet.species, "species_name": SPECIES[pet.species], "state": pet.state,
        "illness": pet.illness, "illness_name": ILLNESS_NAME.get(pet.illness or ""), "needs": needs,
        "treat_cost": TREAT_COST, "clinic_cost": clinic_cost(pet, now), "shelter_cost": shelter_cost(pet, now),
        "days_in_state": (now - pet.state_since).days, "age_days": age,
        "sex": pet.sex, "sex_name": SEX_NAME[pet.sex], "stage": stage_of(age), "adult_in_days": max(0, ADULT_DAYS - age),
    }


def act(s: Session, user: db.User, pet: db.Pet, need: str, now: datetime) -> dict:
    if need not in NEEDS:
        raise GameError("necesidad desconocida", 404)
    tick(s, pet, now)
    if pet.state in ("clinic", "shelter", "lost"):
        raise GameError(f"{pet.name} no está con nosotros ahora mismo.")
    since = now - WINDOW
    done = s.scalar(select(func.count()).select_from(db.Act).where(db.Act.pet_id == pet.id, db.Act.need == need, db.Act.excess.is_(False), db.Act.at > since))
    if done < TARGETS[pet.species][need]:
        s.add(db.Act(pet_id=pet.id, need=need, at=now, excess=False))
        return {"excess": False, "stage": 0}
    s.add(db.Act(pet_id=pet.id, need=need, at=now, excess=True))
    s.flush()
    floor = max(since, pet.ladder_reset_at)
    stage = min(3, s.scalar(select(func.count()).select_from(db.Act).where(db.Act.pet_id == pet.id, db.Act.excess.is_(True), db.Act.at >= floor)))
    if stage == 2 and pet.state == "ok":
        pet.state, pet.illness, pet.state_since = "ill", NEED_ILLNESS[need], now
    elif stage >= 3:
        pet.state, pet.state_since = "clinic", now
    return {"excess": True, "stage": stage}


def treat(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    tick(s, pet, now)
    if pet.state != "ill":
        raise GameError(f"{pet.name} no está enfermo.")
    _spend(user, TREAT_COST)
    if pet.illness == "neglect":
        pet.baseline_at = now
    pet.state, pet.illness, pet.state_since = "ok", None, now


def discharge(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    tick(s, pet, now)
    if pet.state != "clinic":
        raise GameError(f"{pet.name} no está en la clínica.")
    _spend(user, clinic_cost(pet, now))
    pet.state, pet.illness, pet.state_since = "ok", None, now
    pet.ladder_reset_at = pet.baseline_at = now


def reclaim(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    tick(s, pet, now)
    if pet.state != "shelter":
        raise GameError(f"{pet.name} no está en la protectora.")
    _spend(user, shelter_cost(pet, now))
    pet.state, pet.illness, pet.state_since = "ok", None, now
    pet.ladder_reset_at = pet.baseline_at = now
