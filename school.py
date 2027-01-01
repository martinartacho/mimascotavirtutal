from __future__ import annotations

import json
import random
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

import db
import i18n
import pets
import shop

ORDERS = {"sit": ("Sentarse", "imitate"), "paw": ("Dar la pata", "imitate"), "stay": ("Quieto", "timing"), "come": ("Ven", "timing")}
GESTURES = 4
SHOW_SECONDS = 1.2
MAX_MISTAKES = 1
TRIES = 3
HITS_NEEDED = 2
TIMING = {"stay": (1.2, 0.30), "come": (0.8, 0.22)}
ZONE_STEP = 0.03
ZONE_MIN = 0.12
LAG_SECONDS = 0.15
MIN_TAP_GAP_MS = 400


def marker(ms: int, trip: float) -> float:
    u = (ms / 1000 / trip) % 2
    return u if u <= 1 else 2 - u


def zone_width(order: str, passes: int) -> float:
    return round(max(ZONE_MIN, TIMING[order][1] - ZONE_STEP * passes), 4)


def skills(s: Session, pet: db.Pet) -> dict[str, db.SchoolSkill]:
    return {r.skill: r for r in s.scalars(select(db.SchoolSkill).where(db.SchoolSkill.pet_id == pet.id)).all()}


def blocker(s: Session, pet: db.Pet, now: datetime) -> str:
    if pet.pause_until is not None:
        return f"{pet.name} está de vacaciones."
    if pet.frozen or pet.state != "ok":
        return i18n.gender(f"{pet.name} tiene que estar {{sano|sana}} y en casa para ir a la escuela.", pet.sex)
    if pets.affection_now(s, pet, now) < 1:
        return i18n.gender(f"{pet.name} está triste: dale afecto antes de llevar{{lo|la}} a la escuela.", pet.sex)
    if pet.schooled_at is not None and pet.schooled_at >= pets.day_start(now):
        return f"{pet.name} ya ha tenido su clase de hoy: mañana, más."
    return ""


def view(s: Session, pet: db.Pet, now: datetime) -> dict:
    mine = skills(s, pet)
    needed = pets.CFG["school_passes"]
    orders = []
    for key, (name, game) in ORDERS.items():
        row = mine.get(key)
        orders.append({"key": key, "name": name, "passes": min(row.passes, needed) if row else 0, "learned": bool(row and row.learned_at),
                       "playable": game is not None})
    reason = blocker(s, pet, now)
    return {"can": not reason, "reason": reason, "cost": pets.CFG["school_cost"], "have": shop.qty(s, pet.user_id, "svc:school"), "needed": needed,
            "orders": orders, "diploma": pet.diploma_at is not None, "affection": pets.CFG["school_affection"], "slow": pets.CFG["school_slow"]}


def start(s: Session, user: db.User, pet: db.Pet, order: str, now: datetime) -> dict:
    pets.tick(s, pet, now)
    pets.at_home(pet)
    reason = blocker(s, pet, now)
    if reason:
        raise pets.GameError(reason)
    if order not in ORDERS:
        raise pets.GameError("Esa orden no existe.", 404)
    mine = skills(s, pet)
    if mine.get(order) is not None and mine[order].learned_at:
        raise pets.GameError(f"{pet.name} ya sabe «{ORDERS[order][0]}».")
    if shop.qty(s, user.id, "svc:school") < 1:
        raise pets.GameError(f"Primero compra una «Clase de adiestramiento» en el 🛒 Súper (🎟️ Servicios): {pets.CFG['school_cost']} ratos.")
    shop.take(s, user.id, "svc:school")
    pet.schooled_at = now
    passes = mine[order].passes if order in mine else 0
    if ORDERS[order][1] == "timing":
        trip = TIMING[order][0]
        width = zone_width(order, passes)
        zones = [round(random.uniform(0.05, 0.95 - width), 3) for _ in range(TRIES)]
        s.merge(db.Kv(key=f"school:{pet.id}", value=json.dumps({"order": order, "kind": "timing", "trip": trip, "width": width, "zones": zones, "at": now.isoformat()})))
        return {"kind": "timing", "order": order, "name": ORDERS[order][0], "trip": trip, "width": width, "zones": zones, "tries": TRIES}
    length = 3 + min(passes, 2)
    seq = [random.randrange(GESTURES) for _ in range(length)]
    s.merge(db.Kv(key=f"school:{pet.id}", value=json.dumps({"order": order, "seq": seq, "at": now.isoformat()})))
    return {"kind": "imitate", "order": order, "name": ORDERS[order][0], "sequence": seq, "gestures": GESTURES, "show_seconds": SHOW_SECONDS}


def finish(s: Session, user: db.User, pet: db.Pet, answer: list[int], now: datetime) -> dict:
    row = s.get(db.Kv, f"school:{pet.id}")
    if row is None:
        raise pets.GameError("No hay ninguna clase empezada.")
    data = json.loads(row.value)
    s.delete(row)
    order = data["order"]
    timing = data.get("kind") == "timing"
    took = (now - datetime.fromisoformat(data["at"])).total_seconds()
    gain = pets.add_affection(s, pet, pets.CFG["school_affection"], now)
    name = ORDERS[order][0]
    if timing:
        taps = [int(x) for x in answer][:TRIES]
        plausible = len(taps) == TRIES and all(b - a >= MIN_TAP_GAP_MS for a, b in zip([0] + taps, taps)) and taps[-1] / 1000 <= took + 2
        too_fast = not plausible or took < TRIES * MIN_TAP_GAP_MS / 1000
        margin = LAG_SECONDS / data["trip"]
        hits = sum(1 for z, t_ in zip(data["zones"], taps) if z - margin <= marker(t_, data["trip"]) <= z + data["width"] + margin)
        mistakes = TRIES - hits
        passed = hits >= HITS_NEEDED
    else:
        seq = data["seq"]
        too_fast = took < len(seq) * SHOW_SECONDS
        answer = [int(x) for x in answer][: len(seq)]
        mistakes = len(seq) if too_fast else sum(1 for i, g in enumerate(seq) if i >= len(answer) or answer[i] != g)
        passed = mistakes <= MAX_MISTAKES
    if too_fast:
        pets.log(s, pet, now, "school", f"Clase de «{name}»: no estaban atentos. Afecto {gain}.")
        return {"too_fast": True, "passed": False, "mistakes": mistakes if timing else len(seq), "learned": False, "diploma": False}
    learned = diploma = False
    if passed:
        skill = s.get(db.SchoolSkill, (pet.id, order))
        if skill is None:
            skill = db.SchoolSkill(pet_id=pet.id, skill=order, passes=0)
            s.add(skill)
        skill.passes += 1
        if skill.passes >= pets.CFG["school_passes"] and skill.learned_at is None:
            skill.learned_at = learned_at = now
            learned = True
            pets.log(s, pet, now, "school", f"Aprendió la orden «{name}».")
            s.flush()
            if all(r.learned_at for r in skills(s, pet).values()) and len(skills(s, pet)) == len(ORDERS) and pet.diploma_at is None:
                pet.diploma_at = now
                diploma = True
                pets.log(s, pet, now, "school", "¡Se diplomó en la escuela de adiestramiento!")
    pets.log(s, pet, now, "school", f"Clase de «{name}»: {'bien' if passed else 'hoy no ha salido'}. Afecto {gain}.")
    if passed:
        import awards
        awards.give(s, pet, "train", "Clase aprobada", pets.CFG["train_class"], now)
        if learned:
            awards.give(s, pet, "train", "Orden aprendida", pets.CFG["train_order"], now, capped=False)
        if diploma:
            awards.give(s, pet, "train", "Diploma", pets.CFG["train_diploma"], now, capped=False)
    import achievements
    achievements.check(s, pet, now)
    return {"too_fast": False, "passed": passed, "mistakes": mistakes, "learned": learned, "diploma": diploma}
