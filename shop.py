from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

import db
import pets

SPECIES_ICON = {"cat": "🐱", "dog": "🐶", "rabbit": "🐰"}
SPECIES_PLURAL = {"cat": "gatos", "dog": "perros", "rabbit": "conejos"}
NEED_LABEL = {"food": "comida", "water": "agua", "clean": "limpieza"}

AISLES = {
    "food": "🍽️ Alimentación",
    "clean": "🧼 Limpieza",
    "pharmacy": "💊 Farmacia",
    "toys": "🧸 Juguetes",
    "acc": "🎀 Accesorios",
    "services": "🎟️ Servicios",
}

# stock: item the purchase adds to the pantry; sp: icon of who it is for; fits: species it is meant for ("all" = every pet, None = not made
# for animals); price: key of the admin setting that holds the price of one unit. essential: may be paid in overdraft.
PRODUCTS: dict[str, dict] = {
    "food_cat": {"icon": "🐟", "sp": "🐱", "name": "Pienso para gatos", "aisle": "food", "price": "price_food", "stock": "food:cat", "fits": "cat", "essential": True},
    "food_dog": {"icon": "🍖", "sp": "🐶", "name": "Pienso para perros", "aisle": "food", "price": "price_food", "stock": "food:dog", "fits": "dog", "essential": True},
    "food_rabbit": {"icon": "🥕", "sp": "🐰", "name": "Heno y pienso para conejos", "aisle": "food", "price": "price_food", "stock": "food:rabbit", "fits": "rabbit", "essential": True},
    "water": {"icon": "💧", "sp": "🐾", "name": "Agua fresca", "aisle": "food", "price": "price_water", "stock": "water", "fits": "all", "essential": True},
    "chocolate": {"icon": "🍫", "sp": "🧑", "name": "Tableta de chocolate", "aisle": "food", "price": "price_human", "stock": "bad:chocolate", "fits": None, "essential": False},
    "pizza": {"icon": "🍕", "sp": "🧑", "name": "Pizza familiar", "aisle": "food", "price": "price_human", "stock": "bad:pizza", "fits": None, "essential": False},
    "grapes": {"icon": "🍇", "sp": "🧑", "name": "Bandeja de uvas", "aisle": "food", "price": "price_human", "stock": "bad:grapes", "fits": None, "essential": False},
    "clean_cat": {"icon": "🪣", "sp": "🐱", "name": "Arena para gatos", "aisle": "clean", "price": "price_clean", "stock": "clean:cat", "fits": "cat", "essential": True},
    "clean_dog": {"icon": "🧻", "sp": "🐶", "name": "Bolsas y limpieza para perros", "aisle": "clean", "price": "price_clean", "stock": "clean:dog", "fits": "dog", "essential": True},
    "clean_rabbit": {"icon": "🌾", "sp": "🐰", "name": "Lecho para conejos", "aisle": "clean", "price": "price_clean", "stock": "clean:rabbit", "fits": "rabbit", "essential": True},
    "bleach": {"icon": "🧴", "sp": "🏠", "name": "Lejía", "aisle": "clean", "price": "price_home", "stock": "bad:bleach", "fits": None, "essential": False},
    "floor": {"icon": "🧼", "sp": "🏠", "name": "Limpiador de suelos", "aisle": "clean", "price": "price_home", "stock": "bad:floor", "fits": None, "essential": False},
    "chip": {"icon": "🔖", "sp": "🐾", "name": "Xip (microchip)", "aisle": "pharmacy", "price": "price_chip", "stock": "med:chip", "fits": None, "essential": False},
    "vaccine": {"icon": "💉", "sp": "🐾", "name": "Vacuna", "aisle": "pharmacy", "price": "price_vaccine", "stock": "med:vaccine", "fits": None, "essential": False},
    "license": {"icon": "📄", "sp": "🐾", "name": "Licencia", "aisle": "pharmacy", "price": "price_license", "stock": "med:license", "fits": None, "essential": False},
    "ball": {"icon": "🎾", "sp": "🐾", "name": "Pelota de juego", "aisle": "toys", "price": "price_toy", "units": "ball_games", "stock": "toy:ball", "fits": None, "essential": False},
    "groom": {"icon": "✂️", "sp": "🐾", "name": "Baño y corte", "aisle": "services", "price": "groom_cost", "stock": "svc:groom", "fits": None, "essential": False},
    "school": {"icon": "🎓", "sp": "🐾", "name": "Clase de adiestramiento", "aisle": "services", "price": "school_cost", "stock": "svc:school", "fits": None, "essential": False},
    "holiday": {"icon": "🏖️", "sp": "🐾", "name": "Día de vacaciones", "aisle": "services", "price": "pause_cost_day", "stock": "svc:holiday", "fits": None, "essential": False},
    "collar": {"icon": "🦮", "sp": "🐱🐶", "name": "Collar", "aisle": "acc", "price": "price_accessory", "stock": "acc:collar", "fits": None, "essential": False},
    "cage": {"icon": "🏠", "sp": "🐰", "name": "Jaula", "aisle": "acc", "price": "price_accessory", "stock": "acc:cage", "fits": None, "essential": False},
    "hat": {"icon": "🎩", "sp": "🐾", "name": "Sombrero", "aisle": "acc", "price": "price_accessory", "stock": "acc:hat", "fits": None, "essential": False},
    "coat": {"icon": "🧥", "sp": "🐶", "name": "Abrigo", "aisle": "acc", "price": "price_accessory", "stock": "acc:coat", "fits": None, "essential": False},
}
STOCK_LABEL = {p["stock"]: p["name"] for p in PRODUCTS.values()}
STOCK_LABEL["toy:ball"] = "Pelota de juego (partidas)"
STOCK_ICON = {p["stock"]: p["icon"] for p in PRODUCTS.values()}
MAX_PER_PRODUCT = 14


def stock_key(need: str, species: str) -> str | None:
    if need == "water":
        return "water"
    return f"{need}:{species}" if need in ("food", "clean") else None


def price(key: str) -> int:
    return pets.CFG[PRODUCTS[key]["price"]]


def fits(item: str, species: str) -> bool:
    """True for what is meant for this pet: its own food and hygiene, and water."""
    return item == "water" or item.endswith(":" + species) and not item.startswith("bad:")


def label(item: str) -> str:
    return STOCK_LABEL.get(item, item)


def get(s: Session, user_id: int) -> dict[str, int]:
    return {r.item: r.qty for r in s.scalars(select(db.Pantry).where(db.Pantry.user_id == user_id)).all() if r.qty > 0}


def qty(s: Session, user_id: int, item: str) -> int:
    row = s.get(db.Pantry, (user_id, item))
    return row.qty if row else 0


def add(s: Session, user_id: int, item: str, n: int) -> None:
    row = s.get(db.Pantry, (user_id, item))
    if row is None:
        s.add(db.Pantry(user_id=user_id, item=item, qty=n))
    else:
        row.qty += n


def take(s: Session, user_id: int, item: str, n: int = 1) -> None:
    row = s.get(db.Pantry, (user_id, item))
    if row is None or row.qty < n:
        raise pets.GameError("No te queda de eso en la despensa.")
    row.qty -= n


def missing_text(need: str, species: str) -> str:
    if need == "water":
        return "No te queda agua en la despensa: ve al Súper (es gratis) y cárgala."
    return f"No te queda {NEED_LABEL[need]} en la despensa: ve al Súper o compra una ración de emergencia por {pets.CFG['emergency_price']} ratos."


GUEST_AISLES = ('food', 'clean', 'pharmacy', 'toys')


def catalog(species_owned: set[str], guest: bool = False) -> list[dict]:
    out = []
    for aisle, title in AISLES.items():
        if guest and aisle not in GUEST_AISLES:
            continue
        items = [{"key": key, "icon": p["icon"], "sp": p["sp"], "name": p["name"] + (f" ({pets.CFG[p['units']]} partidas)" if p.get("units") else ""), "price": price(key)} for key, p in PRODUCTS.items() if p["aisle"] == aisle]
        out.append({"key": aisle, "title": title, "products": items})
    return out


def pantry_status(s: Session, user_id: int, species: list[str]) -> dict:
    """How many days the pantry lasts for the living pets: the item that runs out first decides."""
    if not species:
        return {"days": None, "level": "none"}
    per_day: dict[str, int] = {}
    for sp in species:
        for need in ("food", "clean"):
            per_day[f"{need}:{sp}"] = per_day.get(f"{need}:{sp}", 0) + pets.TARGETS[sp][need]
        per_day["water"] = per_day.get("water", 0) + pets.TARGETS[sp]["water"]
    stock = get(s, user_id)
    days = min(stock.get(item, 0) // n for item, n in per_day.items())
    return {"days": days, "level": "ok" if days >= 3 else "low" if days >= 1 else "empty"}


def checkout(s: Session, user: db.User, cart: dict[str, int]) -> dict:
    lines = {k: n for k, n in cart.items() if n}
    if not lines:
        raise pets.GameError("el carrito está vacío")
    for key, n in lines.items():
        if key not in PRODUCTS:
            raise pets.GameError("producto desconocido", 404)
        if not 1 <= n <= MAX_PER_PRODUCT:
            raise pets.GameError(f"puedes llevar de 1 a {MAX_PER_PRODUCT} unidades de cada producto")
    total = sum(price(k) * n for k, n in lines.items())
    essential = all(PRODUCTS[k]["essential"] for k in lines)
    if total:
        pets.spend(user, total, essential)
    for key, n in lines.items():
        add(s, user.id, PRODUCTS[key]["stock"], n * (pets.CFG[PRODUCTS[key]["units"]] if PRODUCTS[key].get("units") else 1))
    return {"cost": total, "lines": len(lines)}


def emergency(s: Session, user: db.User, need: str, species: str) -> dict:
    item = stock_key(need, species)
    if item is None or need == "water":
        raise pets.GameError("esa ración no existe")
    cost = pets.CFG["emergency_price"]
    pets.spend(user, cost, True)
    add(s, user.id, item, 1)
    return {"added": 1, "cost": cost}
