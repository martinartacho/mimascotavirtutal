from __future__ import annotations

import random
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

import db
import floors
import pets

# key: (singular, plural, emoji)
ITEMS: dict[str, tuple[str, str, str]] = {
    "shell": ("concha", "conchas", "🐚"), "crab": ("cangrejo", "cangrejos", "🦀"), "ball": ("pelota", "pelotas", "🎾"),
    "flower": ("flor", "flores", "🌼"), "apple": ("manzana", "manzanas", "🍎"), "mushroom": ("seta", "setas", "🍄"),
    "butterfly": ("mariposa", "mariposas", "🦋"), "strawberry": ("fresa", "fresas", "🍓"),
    "leaf": ("hoja", "hojas", "🍂"), "chestnut": ("castaña", "castañas", "🌰"), "bone": ("hueso", "huesos", "🦴"),
}
# key: (text, pyramid floor, items that belong there)
PLACES: dict[str, tuple[str, str, list[str]]] = {
    "beach": ("a la playa", "mind", ["shell", "crab", "ball"]),
    "field": ("al campo", "mind", ["flower", "apple", "mushroom", "butterfly", "strawberry"]),
    "park": ("al parque", "mind", ["leaf", "chestnut", "ball", "bone"]),
}
FLOORS = floors.FLOORS
SCENE_SIZE = 12


def blocker(pet: db.Pet, user: db.User) -> str:
    if user.is_guest:
        return "Modo invitado: crea tu cuenta para usar esto."
    if pet.pause_until is not None:
        return f"{pet.name} está de vacaciones."
    return ""


def _wait() -> timedelta:
    return timedelta(minutes=pets.CFG["quest_wait_min"])


def _new(s: Session, pet: db.Pet, ready_at: datetime, now: datetime) -> db.PetQuest:
    rng = random.Random()
    place = rng.choice(list(PLACES))
    native = PLACES[place][2]
    foreign = rng.random() < 0.3
    item = rng.choice([k for k in ITEMS if k not in native] if foreign else native)
    qty = rng.randint(1, 2) if foreign else rng.randint(2, 3)
    row = db.PetQuest(pet_id=pet.id, place=place, item=item, qty=qty, status="open", created_at=now, ready_at=ready_at)
    s.add(row)
    s.flush()
    return row


def current(s: Session, pet: db.Pet, now: datetime) -> db.PetQuest:
    row = s.scalar(select(db.PetQuest).where(db.PetQuest.pet_id == pet.id).order_by(db.PetQuest.id.desc()).limit(1))
    if row is None:
        return _new(s, pet, now, now)
    if row.status == "done":
        ready = row.done_at + _wait()
        if done_today(s, pet.id, row.done_at) >= pets.CFG["quest_daily_max"]:
            ready = max(ready, pets.day_start(row.done_at) + timedelta(days=1))
        return _new(s, pet, ready, now)
    return row


def scene(row: db.PetQuest) -> list[str]:
    rng = random.Random(row.id)
    pool = [k for k in ITEMS if k != row.item]
    items = [row.item] * row.qty + [row.item] * 1 + [rng.choice(PLACES[row.place][2] + pool) for _ in range(SCENE_SIZE - row.qty - 1)]
    rng.shuffle(items)
    return items


def view(s: Session, pet: db.Pet, user: db.User, now: datetime) -> dict | None:
    if user.is_guest or pet.state != "ok":
        return None
    row = current(s, pet, now)
    wait = max(0, int((row.ready_at - now).total_seconds()))
    place_text, floor, _ = PLACES[row.place]
    name = ITEMS[row.item]
    out = {"status": "waiting" if wait else "active", "wait_seconds": wait, "place": row.place, "place_text": place_text, "floor": floor,
           "affection": pets.CFG["quest_affection"], "points": 0 if floors.base_alarm(s, pet, now) else pets.CFG["quest_points"], "total": done_count(s, pet.id),
           "today": done_today(s, pet.id, now), "daily_max": pets.CFG["quest_daily_max"]}
    if not wait:
        out.update({"item": row.item, "qty": row.qty, "emoji": name[2], "scene": [{"k": k, "e": ITEMS[k][2]} for k in scene(row)],
                    "text": f"Lleva a {pet.name} de excursión {place_text} y encuentra {row.qty} {name[1] if row.qty != 1 else name[0]}."})
    return out


def done_today(s: Session, pet_id: int, now: datetime) -> int:
    from sqlalchemy import func

    return s.scalar(select(func.count()).select_from(db.PetQuest).where(
        db.PetQuest.pet_id == pet_id, db.PetQuest.status == "done", db.PetQuest.done_at >= pets.day_start(now))) or 0


def done_count(s: Session, pet_id: int) -> int:
    from sqlalchemy import func

    return s.scalar(select(func.count()).select_from(db.PetQuest).where(db.PetQuest.pet_id == pet_id, db.PetQuest.status == "done")) or 0


def points(s: Session, pet_id: int) -> dict[str, int]:
    got = {r.floor: r.points for r in s.scalars(select(db.PetPoints).where(db.PetPoints.pet_id == pet_id)).all()}
    return {f: got.get(f, 0) for f in FLOORS}


def complete(s: Session, user: db.User, pet: db.Pet, place: str, found: int, now: datetime) -> None:
    pets.tick(s, pet, now)
    pets.at_home(pet)
    reason = blocker(pet, user)
    if reason:
        raise pets.GameError(reason)
    if pet.state != "ok":
        raise pets.GameError(f"{pet.name} no está en condiciones de salir.")
    row = current(s, pet, now)
    if row.ready_at > now:
        raise pets.GameError("Todavía no hay un objetivo nuevo: espera un poco.")
    if place != row.place:
        raise pets.GameError("Ese no es el lugar del objetivo.", 422)
    if found < row.qty:
        raise pets.GameError("Aún faltan objetos por encontrar.", 422)
    row.status, row.done_at = "done", now
    alarm = floors.base_alarm(s, pet, now)
    pets.add_affection(s, pet, pets.CFG["quest_affection"], now)
    place_text, floor, _ = PLACES[row.place]
    name = ITEMS[row.item]
    found_text = f"Excursión {place_text}: encontró {row.qty} {name[1] if row.qty != 1 else name[0]}. Afecto +{pets.CFG['quest_affection']}"
    if alarm:
        pets.log(s, pet, now, "quest", found_text + ". Sin puntos: la base de la pirámide está en alarma.")
        return
    entry = s.get(db.PetPoints, (pet.id, floor)) or db.PetPoints(pet_id=pet.id, floor=floor, points=0)
    entry.points += pets.CFG["quest_points"]
    s.add(entry)
    pets.log(s, pet, now, "quest", f"{found_text}, {FLOOR_TEXT[floor]} +{pets.CFG['quest_points']}.")


FLOOR_TEXT = floors.NAME
