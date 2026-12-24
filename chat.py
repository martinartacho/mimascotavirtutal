from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

import db
import notify
import pets
import plaza
import residents

PHRASES = {
    1: "¡Hola! 👋", 2: "¡Buenos días! ☀️", 3: "¡Buenas noches! 🌙", 4: "¿Qué tal estás?", 5: "¿Jugamos al ping-pong? 🏓",
    6: "¿Quedamos un rato? ☕", 7: "¡Gracias! 🙏", 8: "¡De nada!", 9: "¡Enhorabuena! 🎉", 10: "¡Qué mascota tan bonita! 😍",
    11: "¡Qué bien le sienta ese accesorio! 🎀", 12: "¡Ánimo! 💪", 13: "¡Que se mejore pronto! 🤒", 14: "¡Nos vemos pronto!", 15: "¡Qué alegría verte por aquí! 🐾",
    16: "¡Me ha encantado jugar contigo! 😊", 17: "¡Buen partido! 🏆", 18: "Estoy de vacaciones 🏖️", 19: "¡Felices fiestas! 🎄", 20: "¡Un abrazo! 🤗",
}
DAILY_PER_FRIEND = 10
MAX_UNANSWERED = 3
UNANSWERED_WINDOW = timedelta(days=7)
KEEP = timedelta(days=30)
INBOX = 20


def _unanswered(s: Session, a: db.Pet, b: db.Pet, now: datetime) -> int:
    since = now - UNANSWERED_WINDOW
    last_reply = s.scalar(select(func.max(db.Message.at)).where(db.Message.from_pet_id == b.id, db.Message.to_pet_id == a.id, db.Message.at > since))
    return s.scalar(select(func.count()).select_from(db.Message).where(
        db.Message.from_pet_id == a.id, db.Message.to_pet_id == b.id, db.Message.at > (last_reply or since)))


def blocker(s: Session, a: db.Pet, b: db.Pet, now: datetime) -> str:
    """Why `a` cannot write to its friend `b` right now (empty text = it can)."""
    if residents.is_resident(s, b):
        return f"{b.name} es del Vecindario: solo hace amistades: no lee mensajes."
    if not plaza.can_socialize(a):
        return f"{a.name} necesita el xip para hacer vida social (Clínica)."
    if not plaza.can_socialize(b):
        return f"{b.name} no está con nosotros ahora mismo."
    if b.id not in plaza.friend_ids(s, a.id):
        return "No sois amigas."
    today = s.scalar(select(func.count()).select_from(db.Message).where(
        db.Message.from_pet_id == a.id, db.Message.to_pet_id == b.id, db.Message.at >= pets.day_start(now)))
    if today >= DAILY_PER_FRIEND:
        return f"Ya has escrito a {b.name} {DAILY_PER_FRIEND} veces hoy: mañana, más."
    if _unanswered(s, a, b, now) >= MAX_UNANSWERED:
        return f"Espera a que {b.name} te responda antes de escribirle otra vez."
    return ""


def send_phrase(s: Session, user: db.User, pet: db.Pet, to_id: int, phrase: int, now: datetime) -> None:
    if phrase not in PHRASES:
        raise pets.GameError("Esa frase no existe.", 404)
    other = s.get(db.Pet, to_id)
    if other is None or other.user_id == user.id:
        raise pets.GameError("Esa mascota no está en la plaza.", 404)
    pets.tick(s, pet, now)
    reason = blocker(s, pet, other, now)
    if reason:
        raise pets.GameError(reason)
    fresh = not s.scalar(select(func.count()).select_from(db.Message).where(db.Message.from_pet_id == pet.id, db.Message.to_pet_id == other.id, db.Message.read_at.is_(None)))
    s.add(db.Message(from_pet_id=pet.id, to_pet_id=other.id, kind="phrase", phrase=phrase, at=now))
    if fresh:
        notify.send(s, other.user_id, "greet", f"👋 {pet.name} ({user.alias}) ha escrito a {other.name}. Míralo en la Plaza.", now)
    s.execute(delete(db.Message).where(db.Message.at < now - KEEP))


def _text(m: db.Message) -> str:
    return PHRASES.get(m.phrase or 0, "")


def inbox(s: Session, user_id: int, now: datetime) -> list[dict]:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    out = []
    for m in s.scalars(select(db.Message).where(db.Message.to_pet_id.in_(mine), db.Message.hidden.is_(False), db.Message.at > now - KEEP).order_by(db.Message.id.desc()).limit(INBOX)).all():
        fp, tp = s.get(db.Pet, m.from_pet_id), s.get(db.Pet, m.to_pet_id)
        if fp is None or tp is None:
            continue
        out.append({"id": m.id, "from": {"id": fp.id, "name": fp.name, "species": fp.species, "owner": s.get(db.User, fp.user_id).alias}, "to_pet": {"id": tp.id, "name": tp.name},
                    "text": _text(m), "minutes": max(0, int((now - m.at).total_seconds() // 60)), "unread": m.read_at is None})
    return out


def mark_read(s: Session, user_id: int, now: datetime) -> None:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    s.execute(update(db.Message).where(db.Message.to_pet_id.in_(mine), db.Message.read_at.is_(None)).values(read_at=now))


def view(s: Session, user_id: int, now: datetime) -> dict:
    return {"phrases": [[k, v] for k, v in PHRASES.items()], "inbox": inbox(s, user_id, now)}
