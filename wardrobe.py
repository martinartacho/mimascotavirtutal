from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

import db
import pets
import shop


def _check(s: Session, pet: db.Pet, now: datetime) -> None:
    pets.tick(s, pet, now)
    if pet.state not in ("ok", "ill"):
        raise pets.GameError(f"{pet.name} no está con nosotros ahora mismo.")


def _item(key: str) -> dict:
    if key not in pets.ACC_SPECIES:
        raise pets.GameError("Ese accesorio no existe.", 404)
    return shop.PRODUCTS[key]


def listing(s: Session, user: db.User, pet: db.Pet, now: datetime) -> dict:
    pets.tick(s, pet, now)
    entry = lambda k: {"key": k, "icon": shop.PRODUCTS[k]["icon"], "name": shop.PRODUCTS[k]["name"], "slows": pets.acc_slows(k)}  # noqa: E731
    on = pets.worn(pet)
    mine = []
    for k in pets.ACC_SPECIES:
        have = shop.qty(s, user.id, shop.PRODUCTS[k]["stock"])
        if have:
            mine.append({**entry(k), "have": have, "fits": pet.species in pets.ACC_SPECIES[k]})
    return {"pet": {"id": pet.id, "name": pet.name, "species": pet.species}, "worn": [entry(k) for k in on], "available": mine, "max": pets.MAX_WORN,
            "slows": sum(pets.acc_slows(k) for k in on), "can": pet.state in ("ok", "ill")}


def wear(s: Session, user: db.User, pet: db.Pet, key: str, now: datetime) -> None:
    _check(s, pet, now)
    item = _item(key)
    on = pets.worn(pet)
    if pet.species not in pets.ACC_SPECIES[key]:
        raise pets.GameError(f"{item['name']} no es para {pets.SPECIES[pet.species]}.")
    if key in on:
        raise pets.GameError(f"{pet.name} ya lleva eso.")
    if len(on) >= pets.MAX_WORN:
        raise pets.GameError(f"{pet.name} ya lleva {pets.MAX_WORN} accesorios: quítale uno antes.")
    shop.take(s, user.id, item["stock"])
    pets.add_affection(s, pet, 0, now)
    pet.accessories = ",".join(on + [key])
    pets.log(s, pet, now, "acc", f"Se pone: {item['name']}.")
    import achievements
    achievements.check(s, pet, now)


def unwear(s: Session, user: db.User, pet: db.Pet, key: str, now: datetime) -> None:
    _check(s, pet, now)
    item = _item(key)
    on = pets.worn(pet)
    if key not in on:
        raise pets.GameError(f"{pet.name} no lleva eso.")
    pets.add_affection(s, pet, 0, now)
    pet.accessories = ",".join(k for k in on if k != key) or None
    shop.add(s, user.id, item["stock"], 1)
    pets.log(s, pet, now, "acc", f"Se quita: {item['name']}.")
