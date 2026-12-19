from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

import db
import pets

SPECIES_ICON = {"cat": "🐱", "dog": "🐶", "rabbit": "🐰"}
SPECIES_PLURAL = {"cat": "gatos", "dog": "perros", "rabbit": "conejos"}
NEED_LABEL = {"food": "comida", "water": "agua", "clean": "limpieza"}

AISLES = {
    "food": "🥫 Comida para mascotas",
    "clean": "🧽 Higiene de mascotas",
    "water": "💧 Agua",
    "people": "🧑 Alimentación para personas",
    "home": "🧴 Limpieza del hogar",
}

# stock: item the purchase adds to the pantry; fits: species it is meant for ("all" = every pet, None = not made for animals);
# price: key of the admin setting that holds the price of the pack. essential: may be paid in overdraft.
PRODUCTS: dict[str, dict] = {
    "food_cat": {"icon": "🐟", "name": "Pienso para gatos", "aisle": "food", "qty": 1, "price": "price_food", "stock": "food:cat", "fits": "cat", "essential": True},
    "food_dog": {"icon": "🍖", "name": "Pienso para perros", "aisle": "food", "qty": 1, "price": "price_food", "stock": "food:dog", "fits": "dog", "essential": True},
    "food_rabbit": {"icon": "🥕", "name": "Heno y pienso para conejos", "aisle": "food", "qty": 1, "price": "price_food", "stock": "food:rabbit", "fits": "rabbit", "essential": True},
    "clean_cat": {"icon": "🪣", "name": "Arena para gatos", "aisle": "clean", "qty": 1, "price": "price_clean", "stock": "clean:cat", "fits": "cat", "essential": True},
    "clean_dog": {"icon": "🧻", "name": "Bolsas y limpieza para perros", "aisle": "clean", "qty": 1, "price": "price_clean", "stock": "clean:dog", "fits": "dog", "essential": True},
    "clean_rabbit": {"icon": "🌾", "name": "Lecho para conejos", "aisle": "clean", "qty": 1, "price": "price_clean", "stock": "clean:rabbit", "fits": "rabbit", "essential": True},
    "water": {"icon": "💧", "name": "Agua fresca", "aisle": "water", "qty": 1, "price": "price_water", "stock": "water", "fits": "all", "essential": True},
    "chocolate": {"icon": "🍫", "name": "Tableta de chocolate", "aisle": "people", "qty": 1, "price": "price_human", "stock": "bad:chocolate", "fits": None, "essential": False},
    "pizza": {"icon": "🍕", "name": "Pizza familiar", "aisle": "people", "qty": 1, "price": "price_human", "stock": "bad:pizza", "fits": None, "essential": False},
    "grapes": {"icon": "🍇", "name": "Bandeja de uvas", "aisle": "people", "qty": 1, "price": "price_human", "stock": "bad:grapes", "fits": None, "essential": False},
    "bleach": {"icon": "🧴", "name": "Lejía", "aisle": "home", "qty": 1, "price": "price_home", "stock": "bad:bleach", "fits": None, "essential": False},
    "floor": {"icon": "🧼", "name": "Limpiador de suelos", "aisle": "home", "qty": 1, "price": "price_home", "stock": "bad:floor", "fits": None, "essential": False},
}
STOCK_LABEL = {p["stock"]: p["name"] for p in PRODUCTS.values()}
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


def catalog(species_owned: set[str]) -> list[dict]:
    out = []
    for aisle, title in AISLES.items():
        items = []
        for key, p in PRODUCTS.items():
            if p["aisle"] != aisle:
                continue
            if p["fits"] == "all":
                made_for = "todos"
            elif p["fits"]:
                made_for = f"{SPECIES_ICON[p['fits']]} {SPECIES_PLURAL[p['fits']]}"
            else:
                made_for = "🧑 personas" if aisle == "people" else "🏠 limpieza del hogar"
            per_day = pets.TARGETS[p["fits"]].get(aisle, 1) if p["fits"] in pets.TARGETS else 1 if p["fits"] == "all" else 0
            items.append({"key": key, "icon": p["icon"], "name": p["name"], "qty": p["qty"], "price": price(key), "made_for": made_for, "per_day": per_day,
                          "yours": p["fits"] in species_owned or p["fits"] == "all"})
        out.append({"key": aisle, "title": title, "products": items})
    return out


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
        add(s, user.id, PRODUCTS[key]["stock"], PRODUCTS[key]["qty"] * n)
    return {"cost": total, "lines": len(lines)}


def emergency(s: Session, user: db.User, need: str, species: str) -> dict:
    item = stock_key(need, species)
    if item is None or need == "water":
        raise pets.GameError("esa ración no existe")
    cost = pets.CFG["emergency_price"]
    pets.spend(user, cost, True)
    add(s, user.id, item, 1)
    return {"added": 1, "cost": cost}
