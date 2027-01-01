from __future__ import annotations

import random
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import db
import i18n

NEEDS = ("food", "water", "clean", "move")
SPECIES = {"cat": "gato", "dog": "perro", "rabbit": "conejo"}
TARGETS = {
    "cat": {"food": 1, "water": 1, "clean": 1, "move": 1},
    "dog": {"food": 1, "water": 1, "clean": 2, "move": 2},
    "rabbit": {"food": 2, "water": 1, "clean": 1, "move": 1},
}
GERUND = {"food": "comiendo", "water": "bebiendo", "clean": "limpiando", "move": "moviéndose", "pet": "recibiendo caricias"}
NEED_NAME = {"food": "comer", "water": "beber", "clean": "limpiar", "move": "mover", "pet": "caricias"}
NEED_ILLNESS = {"food": "indigestion", "water": "bloating", "clean": "irritation", "move": "strain"}
ILLNESS_NAME = {"virus": "virus", "epidemic": "epidemia", "indigestion": "empacho", "bloating": "hinchazón", "irritation": "irritación", "strain": "sobreesfuerzo", "neglect": "descuido", "poison": "intoxicación"}
FULL_PHRASE = {
    "food": "¡Ya estoy llen{o}, no puedo más!",
    "water": "¡No me cabe ni una gota más!",
    "clean": "¡Ya estoy limpi{o}! Si sigues, me irritas la piel.",
    "move": "¡Estoy agotad{o}, necesito parar!",
}


LOVE_KINDS = {"pet": ("caricias", "¡Ya estoy llen{o} de mimos!")}
BALL = {"throws": 5, "speed": 150, "size": 1.2, "min_seconds": 2}
BALL_FULL = "¡Estoy agotad{o} de jugar!"


ACC_SPECIES = {"collar": ("cat", "dog"), "cage": ("rabbit",), "hat": ("cat", "dog", "rabbit"), "coat": ("dog",)}
MAX_WORN = 2


def worn(pet: db.Pet) -> list[str]:
    return [k for k in (pet.accessories or "").split(",") if k in ACC_SPECIES]


def acc_slows(key: str) -> int:
    return CFG["acc_decay_hat"] if key == "hat" else CFG["acc_decay_own"]


def affection_now(s: Session, pet: db.Pet, now: datetime) -> float:
    if pet.frozen:
        return float(pet.affection)
    if pet.affection_at is None:
        pet.affection_at = now
        return float(pet.affection)
    company = s.scalar(select(func.count()).select_from(db.Pet).where(db.Pet.user_id == pet.user_id, db.Pet.id != pet.id, db.Pet.state.in_(("ok", "ill")))) > 0
    per_day = CFG["affection_decay_company"] if company else CFG["affection_decay"]
    per_day = max(0, per_day - sum(acc_slows(k) for k in worn(pet)) - (CFG["school_slow"] if pet.diploma_at else 0))
    total = (now - pet.affection_at).total_seconds() / 86400
    groomed_days = 0.0
    if pet.groomed_at is not None:
        end = pet.groomed_at + timedelta(days=CFG["groom_effect_days"])
        groomed_days = max(0.0, (min(now, end) - pet.affection_at).total_seconds() / 86400)
    loss = max(0, per_day - CFG["groom_slow"]) * groomed_days + per_day * (total - groomed_days)
    return max(0.0, pet.affection - loss)


def add_affection(s: Session, pet: db.Pet, points: int, now: datetime) -> int:
    new = min(100, round(affection_now(s, pet, now)) + points)
    pet.affection, pet.affection_at = new, now
    if new >= 100:
        import achievements
        achievements.grant(s, pet, "affection_100", now)
    return new


def love(s: Session, user: db.User, pet: db.Pet, kind: str, now: datetime) -> dict:
    import shop
    if kind not in LOVE_KINDS:
        raise GameError("eso no existe", 404)
    tick(s, pet, now)
    at_home(pet)
    if pet.state not in ("ok", "ill"):
        raise GameError(f"{pet.name} no está con nosotros ahora mismo.")
    busy = busy_state(s, pet, now)
    if busy:
        raise GameError(f"{pet.name} está {GERUND[busy['need']]}: espera {busy['seconds_left']} s.")
    s.add(db.Act(pet_id=pet.id, need="pet", at=now, excess=False))
    current = affection_now(s, pet, now)
    word, full = LOVE_KINDS[kind]
    said = full.replace("{o}", "a" if pet.sex == "f" else "o")
    if round(current) >= 100:
        log(s, pet, now, "love", f"Exceso de {word}: «{said}»")
        return {"excess": True, "phrase": said}
    gain = CFG["affection_pet"]
    new = min(100, round(current) + gain)
    pet.affection, pet.affection_at = new, now
    log(s, pet, now, "love", f"{word.capitalize()}: afecto {round(current)} → {new}.")
    return {"excess": False, "affection": new}


def ball_start(s: Session, user: db.User, pet: db.Pet, now: datetime) -> dict:
    import shop
    tick(s, pet, now)
    at_home(pet)
    if pet.state not in ("ok", "ill"):
        raise GameError(f"{pet.name} no está con nosotros ahora mismo.")
    if round(affection_now(s, pet, now)) >= 100:
        said = BALL_FULL.replace("{o}", "a" if pet.sex == "f" else "o")
        log(s, pet, now, "love", f"Exceso de juego: «{said}»")
        return {"excess": True, "phrase": said}
    if shop.qty(s, user.id, "toy:ball") < 1:
        raise GameError("No te quedan partidas de pelota: compra una en el Súper, pasillo 🧸 Juguetes.")
    shop.take(s, user.id, "toy:ball")
    s.merge(db.Kv(key=f"ball:{pet.id}", value=now.isoformat()))
    return {"excess": False, **BALL}


def ball_finish(s: Session, user: db.User, pet: db.Pet, hits: int, now: datetime) -> dict:
    tick(s, pet, now)
    row = s.get(db.Kv, f"ball:{pet.id}")
    if row is None:
        raise GameError("No hay ninguna partida empezada.")
    started = datetime.fromisoformat(row.value)
    s.delete(row)
    hits = max(0, min(int(hits), BALL["throws"]))
    if (now - started).total_seconds() < BALL["min_seconds"]:
        return {"too_fast": True, "hits": 0, "gain": 0}
    current = affection_now(s, pet, now)
    new = min(100, round(current) + hits * CFG["affection_catch"])
    pet.affection, pet.affection_at = new, now
    log(s, pet, now, "love", f"Juego de la pelota: la recogió {hits} de {BALL['throws']} veces. Afecto {round(current)} → {new}.")
    __import__("social").award(s, pet, "Juego de la pelota", CFG["social_ball"], now)
    return {"too_fast": False, "hits": hits, "gain": new - round(current)}


def phrase(pet: db.Pet, need: str) -> str:
    return FULL_PHRASE[need].replace("{o}", "a" if pet.sex == "f" else "o")

ADULT_DAYS = 7
AGES = {"cria": 0, "joven": 3, "adulto": ADULT_DAYS}
AGE_NAME = {"cria": "Cría", "joven": "Joven", "adulto": "Adulto"}
SEX_NAME = {"f": "hembra", "m": "macho"}
SPECIES_TEXT = {
    "cat": "Independiente y limpio. Necesita comer, beber, limpiar y moverse una vez al día.",
    "dog": "Cariñoso y activo. Come y bebe una vez al día, pero necesita limpieza y ejercicio dos veces al día.",
    "rabbit": "Tranquilo y delicado. Come dos veces al día (heno y pienso); beber, limpiar y moverse, una vez al día.",
}

WINDOW = timedelta(hours=24)
GAME_TZ = ZoneInfo("Europe/Madrid")


def day_start(now: datetime) -> datetime:
    """Start of the game day (00:00 in Madrid) as a naive UTC time, like every date stored in the database."""
    local = now.replace(tzinfo=timezone.utc).astimezone(GAME_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    return local.astimezone(timezone.utc).replace(tzinfo=None)
LATE = timedelta(hours=24)
VERY_LATE = timedelta(hours=48)
NEGLECT_ILL = timedelta(hours=72)
NEGLECT_CLINIC = timedelta(hours=96)
CLINIC_TO_SHELTER = timedelta(days=7)
SHELTER_TO_LOST = timedelta(days=14)

SETTINGS = {
    "start_ratos": ("Ratos con los que empieza cada jugador", 30, 0, 500),
    "pay_weekly": ("Paga semanal (ratos)", 20, 0, 200),
    "price_food": ("Súper: pienso o heno, precio por ración (ratos)", 1, 0, 100),
    "price_clean": ("Súper: arena, bolsas o lecho, precio por ración (ratos)", 1, 0, 100),
    "price_water": ("Súper: agua, precio por ración (ratos)", 0, 0, 100),
    "price_human": ("Súper: comida de personas, precio por unidad (ratos)", 2, 0, 100),
    "price_home": ("Súper: limpieza del hogar, precio por unidad (ratos)", 2, 0, 100),
    "price_accessory": ("Súper: accesorios (collar, jaula, sombrero, abrigo), precio por unidad (ratos)", 5, 0, 200),
    "emergency_price": ("Ración de emergencia (más cara que en el súper, ratos)", 2, 0, 100),
    "reward_move": ("Paseo: ratos que gana el dueño (máximo una vez al día por mascota)", 1, 0, 20),
    "penalty_move": ("Paseo de más (exceso): ratos que se restan", 1, 0, 20),
    "treat_cost": ("Tratamiento de una enfermedad (ratos)", 3, 0, 100),
    "clinic_base": ("Salir de la clínica: precio base (ratos)", 5, 0, 200),
    "clinic_per_day": ("Salir de la clínica: ratos más por cada día dentro", 3, 0, 100),
    "shelter_base": ("Recuperar de la protectora: precio base (ratos)", 15, 0, 300),
    "shelter_per_day": ("Recuperar de la protectora: ratos más por cada día", 3, 0, 100),
    "price_chip": ("Súper (farmacia): xip, para toda la vida (ratos)", 6, 0, 200),
    "price_vaccine": ("Súper (farmacia): vacuna, una por cada etapa de vida (ratos)", 4, 0, 200),
    "price_license": ("Súper (farmacia): licencia, para toda la vida (ratos)", 10, 0, 200),
    "outbreak_min_days": ("Virus y epidemias: mínimo de días entre un brote y el siguiente", 4, 1, 60),
    "outbreak_max_days": ("Virus y epidemias: máximo de días entre un brote y el siguiente", 8, 1, 60),
    "price_toy": ("Súper (juguetes): pelota de juego (ratos)", 2, 0, 100),
    "ball_games": ("Pelota de juego: partidas que da cada pelota comprada", 5, 1, 50),
    "affection_catch": ("Juego de la pelota: puntos de afecto por cada pelota que la mascota recoge", 5, 1, 50),
    "affection_decay": ("Afecto: puntos que baja al día (de 100)", 10, 0, 100),
    "affection_decay_company": ("Afecto: puntos que baja al día si tiene compañía de otra mascota", 6, 0, 100),
    "affection_pet": ("Afecto: puntos que da una caricia", 15, 1, 100),
    "meet_virtual_affection": ("Quedada virtual: afecto que gana cada mascota", 5, 0, 100),
    "meet_virtual_ratos": ("Quedada virtual: ratos que gana quien la propone", 1, 0, 50),
    "meet_online_affection": ("Quedada en línea: afecto que gana cada mascota", 15, 0, 100),
    "meet_online_ratos": ("Quedada en línea: ratos que gana cada jugador", 10, 0, 100),
    "pong_points": ("Ping-pong: puntos para ganar cada tiempo", 3, 1, 10),
    "pong_free_games": ("Ping-pong: partidas al día por pareja con premio completo", 3, 1, 20),
    "pong_affection": ("Ping-pong (premio completo): afecto que gana cada mascota", 10, 0, 100),
    "pong_ratos": ("Ping-pong (premio completo): ratos que gana cada jugador", 5, 0, 100),
    "pong_win_affection": ("Ping-pong (premio completo): afecto extra de quien gana la partida", 5, 0, 100),
    "pong_win_ratos": ("Ping-pong (premio completo): ratos extra de quien gana la partida", 5, 0, 100),
    "pong_round_affection": ("Ping-pong (partidas extra): afecto por cada tiempo ganado", 3, 0, 100),
    "pong_round_ratos": ("Ping-pong (partidas extra): ratos por cada tiempo ganado", 2, 0, 100),
    "acc_decay_own": ("Accesorios: puntos de afecto al día que frena cada accesorio de su especie (collar, jaula, abrigo)", 2, 0, 20),
    "acc_decay_hat": ("Accesorios: puntos de afecto al día que frena el sombrero", 1, 0, 20),
    "action_pause_seconds": ("Pausa entre dos cuidados de una misma mascota (segundos, 0 = sin pausa)", 15, 0, 300),
    "overdraft": ("Descubierto máximo para lo esencial (ratos)", 20, 0, 200),
    "pause_cost_day": ("Súper (servicios): un día de vacaciones, precio por unidad (ratos)", 1, 0, 50),
    "pause_max_days": ("Vacaciones: días máximos de una pausa", 14, 1, 60),
    "pause_cooldown_days": ("Vacaciones: días de espera hasta poder pedir otra pausa", 30, 0, 365),
    "groom_cost": ("Súper (servicios): baño y corte, precio por unidad (ratos)", 4, 0, 100),
    "groom_cooldown_days": ("Peluquería: días de espera hasta volver a ir", 3, 0, 60),
    "groom_affection": ("Peluquería: afecto que gana la mascota al salir", 20, 0, 100),
    "groom_effect_days": ("Peluquería: días que dura «Arreglada»", 3, 0, 60),
    "groom_slow": ("Peluquería: puntos de afecto al día que frena mientras está «Arreglada»", 2, 0, 20),
    "school_cost": ("Súper (servicios): clase de adiestramiento, precio por unidad (ratos)", 3, 0, 100),
    "school_affection": ("Escuela: afecto que gana la mascota por cada clase", 5, 0, 100),
    "school_passes": ("Escuela: clases superadas para aprender una orden", 3, 1, 10),
    "school_slow": ("Escuela: puntos de afecto al día que frena el diploma", 1, 0, 20),
    "invite_reward": ("Invitar amigos: ratos que gana cada uno cuando el amigo ya cuida su mascota", 10, 0, 100),
    "invite_days": ("Invitar amigos: días distintos de cuidados que necesita el amigo", 3, 1, 30),
    "invite_cap": ("Invitar amigos: premios como máximo por jugador que invita", 5, 0, 100),
    "guide_days": ("Guía de bienvenida: días desde que se crea la cuenta en que se ofrece", 14, 1, 90),
    "quest_wait_min": ("Objetivos: minutos de espera entre un objetivo cumplido y el siguiente (0 = enseguida)", 0, 0, 1440),
    "quest_daily_max": ("Objetivos: máximo de objetivos por mascota y día", 5, 1, 50),
    "quest_affection": ("Objetivos: afecto que gana la mascota al cumplir uno", 3, 0, 100),
    "quest_points": ("Objetivos: puntos de pirámide que suma al cumplir uno", 2, 0, 20),
    "social_daily_max": ("Necesidades sociales: puntos máximos por mascota y día", 3, 0, 20),
    "social_ball": ("Necesidades sociales: puntos por una partida de pelota", 1, 0, 20),
    "social_meet_virtual": ("Necesidades sociales: puntos por una quedada virtual", 1, 0, 20),
    "social_meet_online": ("Necesidades sociales: puntos por una quedada en línea", 2, 0, 20),
    "social_pong": ("Necesidades sociales: puntos por una partida de ping-pong con premio completo", 1, 0, 20),
    "train_daily_max": ("Entrenamiento amable: puntos máximos por mascota y día (clases)", 3, 0, 20),
    "train_class": ("Entrenamiento amable: puntos por una clase aprobada", 1, 0, 20),
    "train_order": ("Entrenamiento amable: puntos por aprender una orden", 2, 0, 20),
    "train_diploma": ("Entrenamiento amable: puntos por el diploma", 4, 0, 20),
    "social_friend": ("Necesidades sociales: puntos por una nueva amistad", 2, 0, 20),
    "usage_notice_min": ("Aviso de descanso al jugador: minutos al día con el juego a la vista (0 = nunca)", 90, 0, 1440),
    "usage_alert_min": ("Señal para administración: minutos al día (0 = sin señal)", 120, 0, 1440),
    "usage_alert_days": ("Señal para administración: días seguidos por encima", 3, 1, 30),
}
CFG = {k: v[1] for k, v in SETTINGS.items()}
PAY_PERIOD = timedelta(days=7)


def load_settings(s: Session) -> None:
    for row in s.scalars(select(db.Kv).where(db.Kv.key.like("cfg:%"))).all():
        key = row.key[4:]
        if key in SETTINGS and SETTINGS[key][2] <= int(row.value) <= SETTINGS[key][3]:
            CFG[key] = int(row.value)


def save_setting(s: Session, key: str, value: int) -> None:
    if key not in SETTINGS:
        raise GameError("ajuste desconocido", 404)
    _, _, lo, hi = SETTINGS[key]
    if not lo <= value <= hi:
        raise GameError(f"el valor debe estar entre {lo} y {hi}", 422)
    CFG[key] = value
    s.merge(db.Kv(key=f"cfg:{key}", value=str(value)))


def settings_list() -> list[dict]:
    return [{"key": k, "label": v[0], "value": CFG[k], "default": v[1], "min": v[2], "max": v[3]} for k, v in SETTINGS.items()]


def pay_status(user: db.User, now: datetime) -> dict:
    due = (user.last_pay_at or now) + PAY_PERIOD
    left = max(0.0, (due - now).total_seconds() / 3600)
    return {"amount": CFG["pay_weekly"], "ready": left <= 0, "in_hours": round(left, 1)}


def claim_pay(user: db.User, now: datetime) -> int:
    status = pay_status(user, now)
    if not status["ready"]:
        raise GameError(f"Todavía no toca cobrar: faltan {status['in_hours']} horas.")
    user.ratos += CFG["pay_weekly"]
    user.last_pay_at = now
    return CFG["pay_weekly"]


class GameError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def age_label(key: str) -> str:
    return "{adulto|adulta}" if key == "adulto" else AGE_NAME[key].lower()


def clean_name(name: str) -> str:
    return re.sub(r"[{}|]", "", name).strip()


def log(s: Session, pet: db.Pet, at: datetime, kind: str, text: str) -> None:
    s.add(db.Event(pet_id=pet.id, at=at, kind=kind, text=i18n.gender(text, pet.sex)))


def alert(s: Session, pet: db.Pet, at: datetime, kind: str, text: str) -> None:
    """A diary entry that the owner must also hear about, because it happened while they were away."""
    import notify
    text = i18n.gender(text, pet.sex)
    log(s, pet, at, kind, text)
    notify.send(s, pet.user_id, kind, f"{pet.name}: {text}", at)


def _last_care(s: Session, pet: db.Pet, need: str) -> datetime:
    last = s.scalar(select(db.Act.at).where(db.Act.pet_id == pet.id, db.Act.need == need, db.Act.excess.is_(False)).order_by(db.Act.at.desc()).limit(1))
    return max(last, pet.baseline_at) if last else pet.baseline_at


OUTBREAK_NAME = {"virus": "un virus", "epidemic": "una epidemia"}
OUTBREAK_ILL_TO_CLINIC = timedelta(hours=48)
OUTBREAK_BANNER = timedelta(hours=72)


def ensure_outbreaks(s: Session, now: datetime) -> None:
    """The world produces a virus or an epidemic every few days; created lazily, always one in the future."""
    last = s.scalar(select(func.max(db.Outbreak.starts_at)))
    lo, hi = sorted((CFG["outbreak_min_days"], CFG["outbreak_max_days"]))
    while last is None or last <= now:
        last = (last or now) + timedelta(hours=random.randint(lo * 24, hi * 24))
        s.add(db.Outbreak(kind="epidemic" if random.random() < 1 / 3 else "virus", starts_at=last))
        s.flush()


def immune_at(pet: db.Pet, when: datetime) -> bool:
    return pet.vaccine_at is not None and pet.vaccine_at <= when and pet.vaccine_stage == stage_of((when - pet.born_at).days)


def apply_outbreaks(s: Session, pet: db.Pet, now: datetime) -> None:
    ensure_outbreaks(s, now)
    for o in s.scalars(select(db.Outbreak).where(db.Outbreak.id > pet.outbreak_seen, db.Outbreak.starts_at <= now).order_by(db.Outbreak.id)).all():
        pet.outbreak_seen = o.id
        if o.starts_at <= pet.born_at or pet.state != "ok":
            continue
        name = OUTBREAK_NAME[o.kind]
        if immune_at(pet, o.starts_at):
            alert(s, pet, o.starts_at, "immune", f"Llegó {name}: se libró gracias a la vacuna.")
        elif o.kind == "epidemic" or (pet.id * 7919 + o.id * 104729) % 100 < 50:
            pet.state, pet.illness, pet.state_since = "ill", o.kind, o.starts_at
            alert(s, pet, o.starts_at, "ill", f"Llegó {name} y {{lo|la}} contagió: {ILLNESS_NAME[o.kind]}.")
        else:
            alert(s, pet, o.starts_at, "immune", f"Llegó {name}: esta vez no se contagió.")


def skip_past_outbreaks(s: Session, pet: db.Pet, now: datetime) -> None:
    """A pet that has just come into a home was not there for the outbreaks that already happened: they must not infect it afterwards."""
    ensure_outbreaks(s, now)
    pet.outbreak_seen = s.scalar(select(func.max(db.Outbreak.id)).where(db.Outbreak.starts_at <= now)) or 0


def current_outbreak(s: Session, now: datetime) -> dict | None:
    ensure_outbreaks(s, now)
    o = s.scalar(select(db.Outbreak).where(db.Outbreak.starts_at <= now, db.Outbreak.starts_at > now - OUTBREAK_BANNER).order_by(db.Outbreak.starts_at.desc()).limit(1))
    return {"kind": o.kind, "name": OUTBREAK_NAME[o.kind]} if o else None


def on_holiday(pet: db.Pet) -> bool:
    return pet.pause_until is not None


def holiday_blocker(pet: db.Pet, now: datetime) -> str:
    if pet.pause_until is not None:
        return f"{pet.name} ya está de vacaciones."
    if pet.frozen or pet.state != "ok":
        return i18n.gender(f"{pet.name} tiene que estar {{sano|sana}} y en casa para irse de vacaciones.", pet.sex)
    if pet.pause_ended_at:
        wait = pet.pause_ended_at + timedelta(days=CFG["pause_cooldown_days"]) - now
        if wait > timedelta(0):
            return f"{pet.name} podrá volver a irse de vacaciones dentro de {wait.days + 1} días."
    return ""


def holiday_view(s: Session, pet: db.Pet, now: datetime) -> dict:
    left = (pet.pause_until - now) if pet.pause_until else None
    reason = "" if pet.pause_until else holiday_blocker(pet, now)
    return {"on": pet.pause_until is not None, "until": pet.pause_until.isoformat(sep=" ") if pet.pause_until else None,
            "days_left": (left.days + (1 if left.seconds else 0)) if left else 0, "can": not pet.pause_until and not reason, "reason": reason,
            "cost_day": CFG["pause_cost_day"], "max_days": CFG["pause_max_days"], "have": __import__("shop").qty(s, pet.user_id, "svc:holiday")}


def start_holiday(s: Session, user: db.User, pet: db.Pet, days: int, now: datetime) -> None:
    tick(s, pet, now)
    reason = holiday_blocker(pet, now)
    if reason:
        raise GameError(reason)
    if not 1 <= days <= CFG["pause_max_days"]:
        raise GameError(f"Elige entre 1 y {CFG['pause_max_days']} días.", 422)
    import shop
    if shop.qty(s, user.id, "svc:holiday") < days:
        raise GameError(f"Para {days} días de vacaciones compra los que te falten en el 🛒 Súper (🎟️ Servicios): {CFG['pause_cost_day']} ratos cada uno.")
    shop.take(s, user.id, "svc:holiday", days)
    pet.affection, pet.affection_at = round(affection_now(s, pet, now)), now
    pet.frozen, pet.pause_until = True, now + timedelta(days=days)
    log(s, pet, now, "holiday", f"Se fue de vacaciones {days} días.")


def end_holiday(s: Session, pet: db.Pet, now: datetime) -> None:
    """Back from holiday, on the planned day or earlier; the clocks restart from the real end of the break."""
    end = min(now, pet.pause_until)
    pet.frozen, pet.pause_until, pet.pause_ended_at = False, None, end
    pet.baseline_at = pet.ladder_reset_at = pet.affection_at = end
    ensure_outbreaks(s, now)
    pet.outbreak_seen = s.scalar(select(func.coalesce(func.max(db.Outbreak.id), 0)).where(db.Outbreak.starts_at <= end))
    log(s, pet, end, "holiday_end", "Volvió de vacaciones.")


def stop_holiday(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    if pet.pause_until is None:
        raise GameError(f"{pet.name} no está de vacaciones.")
    end_holiday(s, pet, now)


def groomed(pet: db.Pet, now: datetime) -> bool:
    return pet.groomed_at is not None and now < pet.groomed_at + timedelta(days=CFG["groom_effect_days"])


def groom_blocker(pet: db.Pet, now: datetime) -> str:
    if pet.pause_until is not None:
        return f"{pet.name} está de vacaciones."
    if pet.frozen or pet.state != "ok":
        return i18n.gender(f"{pet.name} tiene que estar {{sano|sana}} y en casa para ir a la peluquería.", pet.sex)
    if pet.groomed_at is not None:
        wait = pet.groomed_at + timedelta(days=CFG["groom_cooldown_days"]) - now
        if wait > timedelta(0):
            return f"{pet.name} podrá volver a la peluquería dentro de {wait.days + 1} días."
    return ""


def groom_view(s: Session, pet: db.Pet, now: datetime) -> dict:
    reason = groom_blocker(pet, now)
    left = (pet.groomed_at + timedelta(days=CFG["groom_effect_days"]) - now) if groomed(pet, now) else None
    wait = (pet.groomed_at + timedelta(days=CFG["groom_cooldown_days"]) - now) if pet.groomed_at is not None else None
    return {"can": not reason, "reason": reason, "cost": CFG["groom_cost"], "affection": CFG["groom_affection"], "effect_days": CFG["groom_effect_days"],
            "slow": CFG["groom_slow"], "on": left is not None, "days_left": (left.days + (1 if left.seconds else 0)) if left else 0,
            "wait_days": (wait.days + (1 if wait.seconds else 0)) if wait is not None and wait > timedelta(0) else 0,
            "have": __import__("shop").qty(s, pet.user_id, "svc:groom")}


def groom(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    tick(s, pet, now)
    reason = groom_blocker(pet, now)
    if reason:
        raise GameError(reason)
    import shop
    if shop.qty(s, user.id, "svc:groom") < 1:
        raise GameError(f"Primero compra un «Baño y corte» en el 🛒 Súper (🎟️ Servicios): {CFG['groom_cost']} ratos.")
    shop.take(s, user.id, "svc:groom")
    add_affection(s, pet, CFG["groom_affection"], now)
    pet.groomed_at = now
    log(s, pet, now, "groom", f"Baño y corte en la peluquería. Afecto +{CFG['groom_affection']}.")


def at_home(pet: db.Pet) -> None:
    if pet.pause_until is not None:
        raise GameError(i18n.gender(f"{pet.name} está de vacaciones: vuelve a casa para atender{{lo|la}}.", pet.sex))


def tick(s: Session, pet: db.Pet, now: datetime) -> None:
    """Consequences of neglect and of time spent in the clinic or the shelter, applied when the pet is looked at."""
    if pet.pause_until is not None:
        if now < pet.pause_until:
            return
        end_holiday(s, pet, now)
    if pet.frozen:
        return
    apply_outbreaks(s, pet, now)
    if pet.state == "ill" and pet.illness in ("virus", "epidemic") and now >= pet.state_since + OUTBREAK_ILL_TO_CLINIC:
        pet.state, pet.state_since = "clinic", pet.state_since + OUTBREAK_ILL_TO_CLINIC
        alert(s, pet, pet.state_since, "clinic", "Ingresó en la clínica: 48 horas {enfermo|enferma} sin tratamiento.")
    if pet.state in ("ok", "ill"):
        oldest = min(_last_care(s, pet, n) for n in NEEDS)
        idle = now - oldest
        if idle >= NEGLECT_ILL and pet.state == "ok":
            pet.state, pet.illness, pet.state_since = "ill", "neglect", oldest + NEGLECT_ILL
            alert(s, pet, pet.state_since, "ill", "Enfermó por descuido: 72 horas sin atender alguna necesidad.")
        if idle >= NEGLECT_CLINIC:
            pet.state, pet.state_since = "clinic", oldest + NEGLECT_CLINIC
            alert(s, pet, pet.state_since, "clinic", "Ingresó en la clínica por descuido: 96 horas sin atender alguna necesidad.")
    if pet.state == "clinic" and now >= pet.state_since + CLINIC_TO_SHELTER:
        pet.state, pet.state_since = "shelter", pet.state_since + CLINIC_TO_SHELTER
        alert(s, pet, pet.state_since, "shelter", "Pasó a la protectora tras 7 días en la clínica.")
    if pet.state == "shelter" and not pet.chip_at and now >= pet.state_since + SHELTER_TO_LOST:
        pet.state, pet.state_since = "lost", pet.state_since + SHELTER_TO_LOST
        alert(s, pet, pet.state_since, "lost", "Se perdió para siempre tras 14 días en la protectora.")


def spend(user: db.User, cost: int, essential: bool = True) -> None:
    floor = -CFG["overdraft"] if essential else 0
    if user.ratos - cost < floor:
        raise GameError(f"No tienes ratos suficientes: cuesta {cost} y tienes {user.ratos}.")
    user.ratos -= cost


_spend = spend


def clinic_cost(pet: db.Pet, now: datetime) -> int:
    return CFG["clinic_base"] + CFG["clinic_per_day"] * ((now - pet.state_since).days if pet.state == "clinic" else 0)


def shelter_cost(pet: db.Pet, now: datetime) -> int:
    return CFG["shelter_base"] + CFG["shelter_per_day"] * ((now - pet.state_since).days if pet.state == "shelter" else 0)


def stage_of(age_days: int) -> str:
    return "adulto" if age_days >= ADULT_DAYS else "joven" if age_days >= AGES["joven"] else "cria"


def vaccinated(pet: db.Pet, now: datetime) -> bool:
    return immune_at(pet, now)


def license_blocker(pet: db.Pet, now: datetime) -> str:
    if pet.licensed_at:
        return ""
    if not pet.chip_at:
        return "Primero necesita el xip."
    if not vaccinated(pet, now):
        return "Necesita la vacuna de su etapa actual."
    return ""


def clinic_view(s: Session, user_id: int, pet: db.Pet, now: datetime) -> dict:
    import shop
    have = lambda k: shop.qty(s, user_id, "med:" + k)  # noqa: E731
    return {
        "chip": {"done": bool(pet.chip_at), "price": CFG["price_chip"], "have": have("chip")},
        "vaccine": {"done": vaccinated(pet, now), "price": CFG["price_vaccine"], "have": have("vaccine"), "stage": stage_of((now - pet.born_at).days)},
        "license": {"done": bool(pet.licensed_at), "price": CFG["price_license"], "have": have("license"), "blocker": license_blocker(pet, now)},
    }


def clinic_service(s: Session, user: db.User, pet: db.Pet, kind: str, now: datetime) -> None:
    import shop
    if kind not in ("chip", "vaccine", "license"):
        raise GameError("servicio desconocido", 404)
    tick(s, pet, now)
    at_home(pet)
    if pet.state not in ("ok", "ill"):
        raise GameError(f"{pet.name} no está con nosotros ahora mismo.")
    if kind == "chip":
        if pet.chip_at:
            raise GameError(f"{pet.name} ya tiene el xip.")
        shop.take(s, user.id, "med:chip")
        pet.chip_at = now
        log(s, pet, now, "clinic_svc", "Le pusieron el xip.")
    elif kind == "vaccine":
        if vaccinated(pet, now):
            raise GameError(f"{pet.name} ya tiene la vacuna de esta etapa.")
        shop.take(s, user.id, "med:vaccine")
        pet.vaccine_stage, pet.vaccine_at = stage_of((now - pet.born_at).days), now
        log(s, pet, now, "clinic_svc", f"{{Vacunado|Vacunada}} ({age_label(pet.vaccine_stage)}).")
    else:
        if pet.licensed_at:
            raise GameError(f"{pet.name} ya tiene licencia.")
        blocker = license_blocker(pet, now)
        if blocker:
            raise GameError(blocker)
        shop.take(s, user.id, "med:license")
        pet.licensed_at = now
        log(s, pet, now, "clinic_svc", "Licencia concedida.")


def busy_state(s: Session, pet: db.Pet, now: datetime) -> dict | None:
    """The pet is busy with its last care for a few seconds, so two cares cannot be chained instantly."""
    pause = CFG["action_pause_seconds"]
    if pause <= 0:
        return None
    last = s.execute(select(db.Act.need, db.Act.at).where(db.Act.pet_id == pet.id).order_by(db.Act.at.desc(), db.Act.id.desc()).limit(1)).first()
    if last is None:
        return None
    left = pause - (now - last.at).total_seconds()
    return {"need": last.need, "seconds_left": int(left + 0.999), "pause": pause} if left > 0 else None


def view(s: Session, pet: db.Pet, now: datetime) -> dict:
    tick(s, pet, now)
    age = (now - pet.born_at).days
    since = day_start(now)
    acts = s.scalars(select(db.Act).where(db.Act.pet_id == pet.id, db.Act.at >= since)).all()
    affection = affection_now(s, pet, now)
    sad = affection < 1
    needs = {}
    for n in NEEDS:
        target = TARGETS[pet.species][n]
        done = sum(1 for a in acts if a.need == n and not a.excess)
        over = any(a.need == n and a.excess for a in acts)
        idle = now - _last_care(s, pet, n)
        colour = "over" if over else "ok" if done >= target else "late" if idle >= VERY_LATE else "low" if idle >= LATE else "mid"
        needs[n] = {"target": target, "done": min(done, target), "colour": colour}
        if n == "move":
            needs[n]["reward"] = CFG["reward_move"] if not move_reward_taken(s, pet, now) and not sad else 0
    return {
        "id": pet.id, "name": pet.name, "species": pet.species, "species_name": SPECIES[pet.species], "state": pet.state,
        "illness": pet.illness, "illness_name": ILLNESS_NAME.get(pet.illness or ""), "needs": needs,
        "treat_cost": CFG["treat_cost"], "clinic_cost": clinic_cost(pet, now), "shelter_cost": shelter_cost(pet, now),
        "days_in_state": (now - pet.state_since).days, "age_days": age,
        "sex": pet.sex, "sex_name": SEX_NAME[pet.sex], "stage": stage_of(age), "adult_in_days": max(0, ADULT_DAYS - age),
        "affection": round(affection), "sad": sad, "toys": __import__("shop").qty(s, pet.user_id, "toy:ball"),
        "company": s.scalar(select(func.count()).select_from(db.Pet).where(db.Pet.user_id == pet.user_id, db.Pet.id != pet.id, db.Pet.state.in_(("ok", "ill")))) > 0,
        "friends": __import__("plaza").friends_count(s, pet.id), "busy": busy_state(s, pet, now), "clinic": clinic_view(s, pet.user_id, pet, now), "worn": [__import__("shop").PRODUCTS[k]["icon"] for k in worn(pet)], "vaccinated": vaccinated(pet, now), "licensed": bool(pet.licensed_at), "chipped": bool(pet.chip_at), "holiday": holiday_view(s, pet, now), "groom": groom_view(s, pet, now), "groomed": groomed(pet, now), "school": __import__("school").view(s, pet, now), "diploma": pet.diploma_at is not None,
    }


def move_reward_taken(s: Session, pet: db.Pet, now: datetime) -> bool:
    return bool(s.scalar(select(func.count()).select_from(db.Event).where(db.Event.pet_id == pet.id, db.Event.kind == "reward", db.Event.at >= day_start(now))))


def act(s: Session, user: db.User, pet: db.Pet, need: str, now: datetime) -> dict:
    if need not in NEEDS:
        raise GameError("necesidad desconocida", 404)
    tick(s, pet, now)
    at_home(pet)
    if pet.state in ("clinic", "shelter", "lost"):
        raise GameError(f"{pet.name} no está con nosotros ahora mismo.")
    busy = busy_state(s, pet, now)
    if busy:
        raise GameError(f"{pet.name} está {GERUND[busy['need']]}: espera {busy['seconds_left']} s.")
    import shop
    item = shop.stock_key(need, pet.species)
    if item and shop.qty(s, user.id, item) < 1:
        raise GameError(shop.missing_text(need, pet.species))
    if item:
        shop.take(s, user.id, item)
    since = day_start(now)
    done = s.scalar(select(func.count()).select_from(db.Act).where(db.Act.pet_id == pet.id, db.Act.need == need, db.Act.excess.is_(False), db.Act.at >= since))
    if done < TARGETS[pet.species][need]:
        cost = 0
        s.add(db.Act(pet_id=pet.id, need=need, at=now, excess=False))
        log(s, pet, now, "care", f"Atención: {NEED_NAME[need]}.")
        earned = 0
        if need == "move" and CFG["reward_move"] and not move_reward_taken(s, pet, now) and affection_now(s, pet, now) >= 1:
            earned = CFG["reward_move"]
            user.ratos += earned
            log(s, pet, now, "reward", f"Paseo del día: +{earned} ratos.")
        return {"excess": False, "stage": 0, "earned": earned}
    cost = 0
    if need == "move" and CFG["penalty_move"]:
        _spend(user, CFG["penalty_move"])
        cost += CFG["penalty_move"]
    s.add(db.Act(pet_id=pet.id, need=need, at=now, excess=True))
    s.flush()
    floor = max(since, pet.ladder_reset_at)
    stage = min(3, s.scalar(select(func.count()).select_from(db.Act).where(db.Act.pet_id == pet.id, db.Act.excess.is_(True), db.Act.at >= floor)))
    log(s, pet, now, "excess", f"Exceso de {NEED_NAME[need]} (nº {stage} hoy)" + (f"{' (−' + str(cost) + ' ratos)' if cost else ''}: «{phrase(pet, need)}»" if stage == 1 else (f" (−{cost} ratos)." if cost else ".")))
    if stage == 2 and pet.state == "ok":
        pet.state, pet.illness, pet.state_since = "ill", NEED_ILLNESS[need], now
        log(s, pet, now, "ill", f"Enfermó por exceso: {ILLNESS_NAME[pet.illness]}.")
    elif stage >= 3:
        pet.state, pet.state_since = "clinic", now
        log(s, pet, now, "clinic", "Ingresó en la clínica por excesos repetidos.")
    return {"excess": True, "stage": stage, "phrase": phrase(pet, need)}


def treat(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    tick(s, pet, now)
    if pet.state != "ill":
        raise GameError(i18n.gender(f"{pet.name} no está {{enfermo|enferma}}.", pet.sex))
    _spend(user, CFG["treat_cost"])
    log(s, pet, now, "treat", f"Tratamiento aplicado: −{CFG['treat_cost']} ratos. Se curó.")
    if pet.illness == "neglect":
        pet.baseline_at = now
    pet.state, pet.illness, pet.state_since = "ok", None, now


def discharge(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    tick(s, pet, now)
    if pet.state != "clinic":
        raise GameError(f"{pet.name} no está en la clínica.")
    cost = clinic_cost(pet, now)
    _spend(user, cost)
    log(s, pet, now, "discharge", f"Salió de la clínica tras {(now - pet.state_since).days} días: −{cost} ratos.")
    pet.state, pet.illness, pet.state_since = "ok", None, now
    pet.ladder_reset_at = pet.baseline_at = now


def reclaim(s: Session, user: db.User, pet: db.Pet, now: datetime) -> None:
    tick(s, pet, now)
    if pet.state != "shelter":
        raise GameError(f"{pet.name} no está en la protectora.")
    cost = shelter_cost(pet, now)
    _spend(user, cost)
    log(s, pet, now, "reclaim", f"{{Recuperado|Recuperada}} de la protectora: −{cost} ratos.")
    pet.state, pet.illness, pet.state_since = "ok", None, now
    pet.ladder_reset_at = pet.baseline_at = now


def diary(s: Session, pet: db.Pet, now: datetime) -> list[dict]:
    tick(s, pet, now)
    rows = s.scalars(select(db.Event).where(db.Event.pet_id == pet.id).order_by(db.Event.at.desc(), db.Event.id.desc()).limit(200)).all()
    return [{"at": e.at.isoformat(sep=" "), "kind": e.kind, "text": e.text} for e in rows]


def backfill_diary(s: Session) -> None:
    """Pets created before the diary existed: rebuild what is known from their acts and current state."""
    for pet in s.scalars(select(db.Pet)).all():
        if s.scalar(select(func.count()).select_from(db.Event).where(db.Event.pet_id == pet.id)):
            continue
        log(s, pet, pet.born_at, "adopted", f"{{Adoptado|Adoptada}}: {SPECIES[pet.species]} {SEX_NAME[pet.sex]} (historial reconstruido).")
        for a in s.scalars(select(db.Act).where(db.Act.pet_id == pet.id).order_by(db.Act.at)).all():
            log(s, pet, a.at, "excess" if a.excess else "care", ("Exceso de " if a.excess else "Atención: ") + NEED_NAME[a.need] + ".")
        later = {"ill": ("ill", "Enfermó: " + ILLNESS_NAME.get(pet.illness or "", "")), "clinic": ("clinic", "Ingresó en la clínica."),
                 "shelter": ("shelter", "Pasó a la protectora."), "lost": ("lost", "Se perdió para siempre.")}
        if pet.state in later:
            log(s, pet, pet.state_since, *later[pet.state])
    s.commit()


def give(s: Session, user: db.User, pet: db.Pet, item: str, now: datetime) -> str:
    """Give the pet something from the pantry that is not meant for it: it falls ill."""
    import shop
    tick(s, pet, now)
    at_home(pet)
    if pet.state in ("clinic", "shelter", "lost"):
        raise GameError(f"{pet.name} no está con nosotros ahora mismo.")
    if item.startswith("acc:"):
        raise GameError("Eso es un accesorio: se pone desde 🏘️ Lugares → 🎀 Accesorios.")
    if item.startswith("toy:"):
        raise GameError("Eso es un juguete: se usa con el botón 🎾 Juego.")
    if item.startswith("med:"):
        raise GameError("Eso se aplica en la 🏥 Clínica de la mascota.")
    if item.startswith("svc:"):
        raise GameError("Eso es un servicio: se usa desde 🏘️ Lugares (✂️ Peluquería o 🏖️ Vacaciones).")
    if shop.fits(item, pet.species):
        raise GameError("Eso es para su cuidado normal: usa los botones de comer, beber o limpiar.")
    if shop.qty(s, user.id, item) < 1:
        raise GameError("No te queda de eso en la despensa.")
    if pet.state == "ill":
        raise GameError(i18n.gender(f"{pet.name} ya está {{malo|mala}}: cúra{{lo|la}} primero.", pet.sex))
    shop.take(s, user.id, item)
    pet.state, pet.illness, pet.state_since = "ill", "poison", now
    name = shop.label(item)
    log(s, pet, now, "ill", f"Le diste «{name}» y enfermó: intoxicación.")
    return name
