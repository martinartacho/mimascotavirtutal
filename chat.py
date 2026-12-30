from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

import db
import i18n
import live
import moderation
import notify
import pets
import plaza
import residents

DAILY_PER_FRIEND = 30
MAX_UNANSWERED = 3
UNANSWERED_WINDOW = timedelta(days=7)
KEEP = timedelta(days=30)
INBOX = 20
THREAD = 30
MAX_TEXT = 80
TEXT_HOME_DAYS = 7
BAN_DAYS = 7
BAN_AFTER_REPORTS = 3
MIN_GAP = timedelta(seconds=3)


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
        return i18n.gender_pair("No sois {amigos|amigas}.", a.sex, b.sex)
    if s.get(db.ChatBlock, (b.id, a.id)) or s.scalar(select(db.User.chat_muted).where(db.User.id == b.user_id)):
        return f"{b.name} no puede recibir mensajes ahora."
    if s.get(db.ChatBlock, (a.id, b.id)):
        return i18n.gender(f"Has bloqueado a {b.name}: desbloquéa{{lo|la}} para escribirle.", b.sex)
    today = s.scalar(select(func.count()).select_from(db.Message).where(
        db.Message.from_pet_id == a.id, db.Message.to_pet_id == b.id, db.Message.at >= pets.day_start(now)))
    if today >= DAILY_PER_FRIEND:
        return f"Ya has escrito a {b.name} {DAILY_PER_FRIEND} veces hoy: mañana, más."
    if _unanswered(s, a, b, now) >= MAX_UNANSWERED:
        return f"Espera a que {b.name} te responda antes de escribirle otra vez."
    return ""


def text_gate(s: Session, user: db.User, pet: db.Pet, now: datetime) -> str:
    """Why `pet` cannot write yet (empty text = it can). Once unlocked it stays unlocked."""
    if user.email_verified_at is None:
        return "Para escribir, confirma antes tu correo."
    ban = s.get(db.Kv, f"chat_ban:{pet.id}")
    if ban is not None and datetime.fromisoformat(ban.value) > now:
        return f"{pet.name} no puede escribir hasta el {ban.value[:10]}."
    if s.get(db.Kv, f"chat_text:{pet.id}") is None:
        import achievements

        if pet.state != "ok" or achievements._home_days(s, pet, now) < TEXT_HOME_DAYS:
            return i18n.gender(f"Podrás escribir cuando {pet.name} lleve {TEXT_HOME_DAYS} días en casa y esté {{sano|sana}}.", pet.sex)
        s.add(db.Kv(key=f"chat_text:{pet.id}", value=now.isoformat()))
    return ""


def send_text(s: Session, user: db.User, pet: db.Pet, to_id: int, body: str, now: datetime) -> db.Pet:
    other = s.get(db.Pet, to_id)
    if other is None or other.user_id == user.id:
        raise pets.GameError("Esa mascota no está en la plaza.", 404)
    pets.tick(s, pet, now)
    reason = blocker(s, pet, other, now)
    if reason:
        raise pets.GameError(reason)
    gate = text_gate(s, user, pet, now)
    if gate:
        raise pets.GameError(gate)
    clean = " ".join((body or "").split())
    if not clean:
        raise pets.GameError("Escribe algo antes de enviar.")
    if len(clean) > MAX_TEXT:
        raise pets.GameError(f"Máximo {MAX_TEXT} caracteres.")
    refused = moderation.check(clean)
    if refused:
        raise pets.GameError(refused)
    last = s.scalar(select(func.max(db.Message.at)).where(db.Message.from_pet_id == pet.id))
    if last is not None and now - last < MIN_GAP:
        raise pets.GameError("Más despacio: espera unos segundos.")
    s.add(db.Message(from_pet_id=pet.id, to_pet_id=other.id, kind="text", body=clean, at=now))
    notify.send(s, other.user_id, "chat", f"💬 {pet.name} ({user.alias}) ha escrito a {other.name}.", now)
    s.execute(delete(db.Message).where(db.Message.at < now - KEEP))
    return other


def report(s: Session, user: db.User, message_id: int, now: datetime) -> None:
    m = s.get(db.Message, message_id)
    to = s.get(db.Pet, m.to_pet_id) if m else None
    if m is None or to is None or to.user_id != user.id:
        raise pets.GameError("Ese mensaje no existe.", 404)
    if s.get(db.MessageReport, (m.id, user.id)) is None:
        s.add(db.MessageReport(message_id=m.id, reporter_id=user.id, at=now))
    m.hidden = True
    s.flush()
    reported = s.scalar(select(func.count(func.distinct(db.Message.id))).join(db.MessageReport, db.MessageReport.message_id == db.Message.id).where(
        db.Message.from_pet_id == m.from_pet_id, db.Message.at > now - KEEP))
    if reported >= BAN_AFTER_REPORTS:
        s.merge(db.Kv(key=f"chat_ban:{m.from_pet_id}", value=(now + timedelta(days=BAN_DAYS)).isoformat(timespec="seconds")))


def block(s: Session, user: db.User, pet: db.Pet, other_id: int, on: bool, now: datetime) -> bool:
    other = s.get(db.Pet, other_id)
    if other is None or other.user_id == user.id:
        raise pets.GameError("Esa mascota no está en la plaza.", 404)
    row = s.get(db.ChatBlock, (pet.id, other.id))
    if on and row is None:
        s.add(db.ChatBlock(blocker_pet_id=pet.id, blocked_pet_id=other.id, at=now))
    if not on and row is not None:
        s.delete(row)
    return on


def reports_for_admin(s: Session, now: datetime) -> list[dict]:
    out = []
    for r, m in s.execute(select(db.MessageReport, db.Message).join(db.Message, db.Message.id == db.MessageReport.message_id).order_by(db.MessageReport.at.desc()).limit(50)).all():
        sender = s.get(db.Pet, m.from_pet_id)
        reporter = s.get(db.User, r.reporter_id)
        ban = s.get(db.Kv, f"chat_ban:{m.from_pet_id}")
        out.append({"at": r.at.isoformat(sep=" "), "body": m.body or "", "pet_id": m.from_pet_id, "from": f"{sender.name} ({s.get(db.User, sender.user_id).alias})" if sender else "?",
                    "reported_by": reporter.alias if reporter else "?", "banned_until": ban.value[:10] if ban is not None and datetime.fromisoformat(ban.value) > now else ""})
    return out


def _cleared(s: Session, pet_id: int, friend_id: int) -> tuple[int, datetime | None]:
    """What was cleared: every message up to an id (new rows) or up to a moment (rows written before ids were used)."""
    row = s.get(db.Kv, f"chat_clear:{pet_id}:{friend_id}")
    if row is None:
        return 0, None
    if row.value.startswith("id:"):
        return int(row.value[3:]), None
    return 0, datetime.fromisoformat(row.value)


def _is_cleared(s: Session, m: db.Message, pet_id: int, friend_id: int) -> bool:
    last_id, until = _cleared(s, pet_id, friend_id)
    return m.id <= last_id or (until is not None and m.at <= until)


def clear(s: Session, user: db.User, pet: db.Pet, other_id: int, now: datetime) -> None:
    other = s.get(db.Pet, other_id)
    if other is None or other.user_id == user.id:
        raise pets.GameError("Esa mascota no está en la plaza.", 404)
    last = s.scalar(select(func.max(db.Message.id))) or 0
    s.merge(db.Kv(key=f"chat_clear:{pet.id}:{other.id}", value=f"id:{last}"))
    s.execute(update(db.Message).where(db.Message.from_pet_id == other.id, db.Message.to_pet_id == pet.id, db.Message.read_at.is_(None)).values(read_at=now))


def lift_ban(s: Session, pet_id: int) -> None:
    s.execute(delete(db.Kv).where(db.Kv.key == f"chat_ban:{pet_id}"))


def inbox(s: Session, user_id: int, now: datetime) -> list[dict]:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    out = []
    for m in s.scalars(select(db.Message).where(db.Message.to_pet_id.in_(mine), db.Message.hidden.is_(False), db.Message.at > now - KEEP).order_by(db.Message.id.desc()).limit(INBOX)).all():
        fp, tp = s.get(db.Pet, m.from_pet_id), s.get(db.Pet, m.to_pet_id)
        if fp is None or tp is None or _is_cleared(s, m, tp.id, fp.id):
            continue
        out.append({"id": m.id, "from": {"id": fp.id, "name": fp.name, "species": fp.species, "owner": s.get(db.User, fp.user_id).alias}, "to_pet": {"id": tp.id, "name": tp.name},
                    "body": m.body or "", "minutes": max(0, int((now - m.at).total_seconds() // 60)), "unread": m.read_at is None})
    return out


def mark_read(s: Session, user_id: int, now: datetime) -> None:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    s.execute(update(db.Message).where(db.Message.to_pet_id.in_(mine), db.Message.read_at.is_(None)).values(read_at=now))


def view(s: Session, user_id: int, now: datetime) -> dict:
    return {"inbox": inbox(s, user_id, now)}


def thread(s: Session, pet: db.Pet, friend: db.Pet, now: datetime) -> dict:
    if friend.id not in plaza.friend_ids(s, pet.id):
        raise pets.GameError("No sois amigas.", 404)
    pair = ((db.Message.from_pet_id == pet.id) & (db.Message.to_pet_id == friend.id)) | ((db.Message.from_pet_id == friend.id) & (db.Message.to_pet_id == pet.id))
    last_id, until = _cleared(s, pet.id, friend.id)
    rows = s.scalars(select(db.Message).where(pair, db.Message.hidden.is_(False), db.Message.id > last_id, db.Message.at > (until or now - KEEP)).order_by(db.Message.id.desc()).limit(THREAD)).all()
    out = [{"id": m.id, "mine": m.from_pet_id == pet.id, "body": m.body or "", "minutes": max(0, int((now - m.at).total_seconds() // 60)),
            "unread": m.from_pet_id == friend.id and m.read_at is None} for m in reversed(rows)]
    s.execute(update(db.Message).where(db.Message.from_pet_id == friend.id, db.Message.to_pet_id == pet.id, db.Message.read_at.is_(None)).values(read_at=now))
    gate = text_gate(s, s.get(db.User, pet.user_id), pet, now)
    return {"messages": out, "blocker": blocker(s, pet, friend, now), "live": live.hub.online(friend.user_id), "friend": {"name": friend.name, "species": friend.species},
            "text_ok": not gate, "text_reason": gate, "max_text": MAX_TEXT, "blocked": s.get(db.ChatBlock, (pet.id, friend.id)) is not None}
