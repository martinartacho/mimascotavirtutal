from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import db
import i18n
import notify
import pets
import residents
import shop

INVITATION_TTL = timedelta(days=7)
MEETING_TTL = timedelta(minutes=5)
ONLINE_WINDOW = timedelta(minutes=2)
MAX_PENDING_SENT = 5
PLAZA_PAGE = 24
SPECIES_FILTERS = ('cat', 'dog', 'rabbit')


def can_socialize(pet: db.Pet) -> bool:
    return pet.chip_at is not None and pet.state in ("ok", "ill")


def _alive_invitation(now: datetime):
    return or_(db.Invitation.status == "accepted", (db.Invitation.status == "pending") & (db.Invitation.created_at > now - INVITATION_TTL))


def mood(s: Session, pet: db.Pet, now: datetime) -> str:
    if pet.state == "ill":
        return "🤒"
    a = pets.affection_now(s, pet, now)
    return "😢" if a < 1 else "🥺" if a < 30 else "😊"


def friend_ids(s: Session, pet_id: int) -> list[int]:
    rows = s.execute(select(db.Invitation.from_pet_id, db.Invitation.to_pet_id).where(db.Invitation.status == "accepted", or_(db.Invitation.from_pet_id == pet_id, db.Invitation.to_pet_id == pet_id))).all()
    return [b if a == pet_id else a for a, b in rows]


def friends_count(s: Session, pet_id: int) -> int:
    return len(friend_ids(s, pet_id))


def pending_received(s: Session, user_id: int, now: datetime) -> list[db.Invitation]:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    return s.scalars(select(db.Invitation).where(db.Invitation.status == "pending", db.Invitation.created_at > now - INVITATION_TTL, db.Invitation.to_pet_id.in_(mine)).order_by(db.Invitation.id)).all()


def owner_online(s: Session, user_id: int, now: datetime) -> bool:
    seen = s.scalar(select(db.User.last_seen_at).where(db.User.id == user_id))
    return seen is not None and seen > now - ONLINE_WINDOW


def meetings_today(s: Session, pet_id: int, kind: str, now: datetime) -> int:
    return s.scalar(select(func.count()).select_from(db.Meeting).where(
        db.Meeting.kind == kind, db.Meeting.status == "done", db.Meeting.done_at >= pets.day_start(now), or_(db.Meeting.from_pet_id == pet_id, db.Meeting.to_pet_id == pet_id)))


def meet_blocker(s: Session, a: db.Pet, b: db.Pet, kind: str, now: datetime) -> str:
    """Why these two friends cannot meet right now (empty text = they can)."""
    for p in (a, b):
        if residents.is_resident(s, p):
            return f"{p.name} es del Vecindario: solo hace amistades, no sale de casa."
    for p in (a, b):
        if pets.on_holiday(p):
            return f"{p.name} está de vacaciones."
    for p in (a, b):
        if p.chip_at is None:
            return f"{p.name} necesita el xip."
        if p.state != "ok":
            return f"{p.name} no está en condiciones de salir."
        if not pets.vaccinated(p, now):
            return f"{p.name} necesita la vacuna de su etapa."
    if b.id not in friend_ids(s, a.id):
        return i18n.gender_pair("No sois {amigos|amigas}.", a.sex, b.sex)
    for p in (a, b):
        if meetings_today(s, p.id, kind, now):
            return f"{p.name} ya ha tenido una quedada {'virtual' if kind == 'virtual' else 'en línea'} hoy."
    if kind == "online" and not owner_online(s, b.user_id, now):
        return "Su dueño no está en línea ahora mismo."
    return ""


def _finish(s: Session, a: db.Pet, b: db.Pet, kind: str, now: datetime, both_players: bool) -> dict:
    key = "virtual" if kind == "virtual" else "online"
    gain = pets.CFG[f"meet_{key}_affection"]
    ratos = pets.CFG[f"meet_{key}_ratos"]
    pets.add_affection(s, a, gain, now)
    pets.add_affection(s, b, gain, now)
    ua, ub = s.get(db.User, a.user_id), s.get(db.User, b.user_id)
    ua.ratos += ratos
    if both_players:
        ub.ratos += ratos
    how = "virtual" if kind == "virtual" else "en línea"
    pets.log(s, a, now, "meet", f"Quedada {how} con {b.name} ({ub.alias}): afecto +{gain}" + (f", +{ratos} ratos para su dueño." if ratos else "."))
    pets.log(s, b, now, "meet", f"Quedada {how} con {a.name} ({ua.alias}): afecto +{gain}" + (f", +{ratos} ratos para su dueño." if ratos and both_players else "."))
    import social
    for x in (a, b):
        social.award(s, x, "Quedada virtual" if kind == "virtual" else "Quedada en línea", pets.CFG[f"social_meet_{key}"], now)
    return {"gain": gain, "earned": ratos}


def meet(s: Session, user: db.User, pet: db.Pet, to_id: int, kind: str, now: datetime) -> dict:
    if kind not in ("virtual", "online"):
        raise pets.GameError("esa quedada no existe", 404)
    pets.tick(s, pet, now)
    other = s.get(db.Pet, to_id)
    if other is None or other.user_id == user.id:
        raise pets.GameError("Esa mascota no está en la plaza.", 404)
    pets.tick(s, other, now)
    reason = meet_blocker(s, pet, other, kind, now)
    if reason:
        raise pets.GameError(reason)
    if kind == "virtual":
        s.add(db.Meeting(kind=kind, from_pet_id=pet.id, to_pet_id=other.id, status="done", created_at=now, done_at=now))
        result = _finish(s, pet, other, kind, now, both_players=False)
        notify.send(s, other.user_id, "meet", f"☕ {pet.name} ({user.alias}) quedó con {other.name}: afecto +{result['gain']}.", now)
        return {"done": True, **result}
    if s.scalar(select(func.count()).select_from(db.Meeting).where(db.Meeting.kind == "online", db.Meeting.status == "pending", db.Meeting.created_at > now - MEETING_TTL, db.Meeting.from_pet_id == pet.id)):
        raise pets.GameError("Ya has invitado: espera su respuesta unos minutos.")
    s.add(db.Meeting(kind=kind, from_pet_id=pet.id, to_pet_id=other.id, status="pending", created_at=now))
    notify.send(s, other.user_id, "meet", f"🟢 {pet.name} ({user.alias}) te invita a una quedada en línea con {other.name}. Tienes 5 minutos.", now)
    return {"done": False}


def pending_meetings(s: Session, user_id: int, now: datetime) -> list[dict]:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    out = []
    for m in s.scalars(select(db.Meeting).where(db.Meeting.status == "pending", db.Meeting.created_at > now - MEETING_TTL, db.Meeting.to_pet_id.in_(mine)).order_by(db.Meeting.id)).all():
        fp, tp = s.get(db.Pet, m.from_pet_id), s.get(db.Pet, m.to_pet_id)
        out.append({"id": m.id, "from": {"name": fp.name, "species": fp.species, "owner": s.get(db.User, fp.user_id).alias}, "to_pet": {"id": tp.id, "name": tp.name},
                    "seconds_left": int((m.created_at + MEETING_TTL - now).total_seconds())})
    return out


def meeting_answer(s: Session, user: db.User, meeting_id: int, accept: bool, now: datetime) -> dict:
    m = s.get(db.Meeting, meeting_id)
    to = s.get(db.Pet, m.to_pet_id) if m else None
    if m is None or to is None or to.user_id != user.id or m.status != "pending" or m.created_at <= now - MEETING_TTL:
        raise pets.GameError("Esa invitación ya no existe.", 404)
    if not accept:
        m.status = "declined"
        return {"done": False}
    frm = s.get(db.Pet, m.from_pet_id)
    pets.tick(s, frm, now)
    pets.tick(s, to, now)
    reason = meet_blocker(s, frm, to, "online", now)
    if reason:
        raise pets.GameError(reason)
    if not owner_online(s, frm.user_id, now):
        raise pets.GameError("Su dueño ya no está en línea.")
    m.status, m.done_at = "done", now
    result = _finish(s, frm, to, "online", now, both_players=True)
    notify.send(s, frm.user_id, "meet", f"🟢 {to.name} ({user.alias}) aceptó la quedada en línea: afecto +{result['gain']}, ratos +{result['earned']}.", now)
    return {"done": True, **result}


def _entry(s: Session, pet: db.Pet, alias: str, now: datetime, relation: str = "none", invitation_id: int | None = None) -> dict:
    age = (now - pet.born_at).days
    return {"id": pet.id, "name": pet.name, "species": pet.species, "sex": pet.sex, "stage": pets.stage_of(age), "mood": mood(s, pet, now),
            "owner": alias, "worn": [shop.PRODUCTS[k]["icon"] for k in pets.worn(pet)] + (["🎓"] if pet.diploma_at else []), "relation": relation, "invitation_id": invitation_id}


def plaza(s: Session, user: db.User, pet: db.Pet, now: datetime, species: str = "all", page: int = 1) -> dict:
    import achievements
    import chat
    pets.tick(s, pet, now)
    achievements.check(s, pet, now)
    rel: dict[int, tuple[str, int]] = {}
    for inv in s.scalars(select(db.Invitation).where(or_(db.Invitation.from_pet_id == pet.id, db.Invitation.to_pet_id == pet.id), _alive_invitation(now))).all():
        other = inv.to_pet_id if inv.from_pet_id == pet.id else inv.from_pet_id
        rel[other] = ("friends" if inv.status == "accepted" else "sent" if inv.from_pet_id == pet.id else "received", inv.id)
    friend_set = {i for i, (kind, _) in rel.items() if kind == "friends"}
    eligible = (db.Pet.user_id != user.id, db.User.email != residents.SHELTER_EMAIL, db.Pet.chip_at.is_not(None), db.Pet.state.in_(("ok", "ill")))
    if species not in SPECIES_FILTERS:
        species = "all"
    base = select(db.Pet, db.User.alias).join(db.User, db.User.id == db.Pet.user_id).where(*eligible)
    if friend_set:
        base = base.where(db.Pet.id.not_in(friend_set))
    counts = {"all": 0, **{k: 0 for k in SPECIES_FILTERS}}
    for sp, n in s.execute(select(db.Pet.species, func.count()).join(db.User, db.User.id == db.Pet.user_id).where(*eligible, *([db.Pet.id.not_in(friend_set)] if friend_set else [])).group_by(db.Pet.species)).all():
        if sp in counts:
            counts[sp] += n
            counts["all"] += n
    total = counts[species]
    pages = max(1, -(-total // PLAZA_PAGE))
    page = min(max(1, page), pages)
    online = func.coalesce(db.User.last_seen_at > now - ONLINE_WINDOW, False)
    listing = base.where(db.Pet.species == species) if species != "all" else base
    rows = s.execute(listing.order_by(online.desc(), db.Pet.id.desc()).limit(PLAZA_PAGE).offset((page - 1) * PLAZA_PAGE)).all()
    entries = [_entry(s, p, alias, now, *rel.get(p.id, ("none", None))) for p, alias in rows]
    friends = []
    for fid in friend_ids(s, pet.id):
        fp = s.get(db.Pet, fid)
        if fp is not None and fp.state != "lost":
            entry = _entry(s, fp, s.get(db.User, fp.user_id).alias, now, "friends", rel.get(fid, ("", None))[1])
            entry["online"] = owner_online(s, fp.user_id, now)
            entry["meet"] = {k: meet_blocker(s, pet, fp, k, now) for k in ("virtual", "online")}
            import pong
            entry["pong"] = pong.blocker(s, pet, fp, now, pong.clock(), fp.user_id)
            entry["chat"] = chat.blocker(s, pet, fp, now)
            friends.append(entry)
    for f in friends:
        if f["species"] in counts:
            counts[f["species"]] += 1
            counts["all"] += 1
    if species != "all":
        friends = [f for f in friends if f["species"] == species]
    received = []
    for inv in pending_received(s, user.id, now):
        fp, tp = s.get(db.Pet, inv.from_pet_id), s.get(db.Pet, inv.to_pet_id)
        received.append({"id": inv.id, "from": _entry(s, fp, s.get(db.User, fp.user_id).alias, now, "received", inv.id), "to_pet": {"id": tp.id, "name": tp.name}})
    med = achievements.medals(s, [e["id"] for e in entries + friends])
    for e in entries + friends:
        e["medals"] = med.get(e["id"], [])
    return {"pet": {"id": pet.id, "name": pet.name, "social": can_socialize(pet), "chipped": pet.chip_at is not None},
            "news": achievements.news(s, user, now), "chat": chat.view(s, user.id, now), "plaza": entries, "friends": friends, "page": {"n": page, "pages": pages, "size": PLAZA_PAGE, "total": total, "species": species}, "counts": counts, "received": received,
            "meet_cfg": {"va": pets.CFG["meet_virtual_affection"], "vr": pets.CFG["meet_virtual_ratos"], "oa": pets.CFG["meet_online_affection"], "or": pets.CFG["meet_online_ratos"]}}


def _link(s: Session, a: db.Pet, b: db.Pet, now: datetime) -> None:
    pets.log(s, a, now, "friend", f"Ahora es amiga de {b.name} ({s.get(db.User, b.user_id).alias}).".replace("amiga", "amiga" if a.sex == "f" else "amigo"))
    pets.log(s, b, now, "friend", f"Ahora es amiga de {a.name} ({s.get(db.User, a.user_id).alias}).".replace("amiga", "amiga" if b.sex == "f" else "amigo"))
    import achievements
    import social
    achievements.check(s, a, now)
    achievements.check(s, b, now)
    for x in (a, b):
        social.award(s, x, "Nueva amistad", pets.CFG["social_friend"], now)
    for x, y in ((a, b), (b, a)):
        notify.send(s, x.user_id, "friend", i18n.gender_pair(f"🤝 {x.name} y {y.name} ({s.get(db.User, y.user_id).alias}) ya son {{amigos|amigas}}.", x.sex, y.sex), now)


def invite(s: Session, user: db.User, pet: db.Pet, to_id: int, now: datetime) -> str:
    pets.tick(s, pet, now)
    if not pet.chip_at:
        raise pets.GameError(f"{pet.name} necesita el xip para hacer vida social (Clínica).")
    if pet.state not in ("ok", "ill"):
        raise pets.GameError(f"{pet.name} no está con nosotros ahora mismo.")
    other = s.get(db.Pet, to_id)
    if other is None or other.user_id == user.id or not can_socialize(other):
        raise pets.GameError("Esa mascota no está en la plaza.", 404)
    existing = s.scalar(select(db.Invitation).where(
        or_((db.Invitation.from_pet_id == pet.id) & (db.Invitation.to_pet_id == other.id), (db.Invitation.from_pet_id == other.id) & (db.Invitation.to_pet_id == pet.id)), _alive_invitation(now)))
    if existing is not None:
        if existing.status == "accepted":
            raise pets.GameError(i18n.gender_pair(f"{pet.name} y {other.name} ya son {{amigos|amigas}}.", pet.sex, other.sex))
        if existing.from_pet_id == pet.id:
            raise pets.GameError("Ya le pediste la amistad: espera su respuesta.")
        existing.status = "accepted"
        _link(s, pet, other, now)
        return "accepted"
    if residents.is_resident(s, other):
        taken = s.scalar(select(func.count()).select_from(db.Invitation).join(db.Pet, db.Pet.id == db.Invitation.from_pet_id).where(
            db.Invitation.to_pet_id == other.id, db.Invitation.status == "accepted", db.Pet.user_id == user.id))
        if taken >= residents.MAX_FRIENDSHIPS_PER_PLAYER:
            raise pets.GameError(f"{other.name} ya ha quedado con mucha gente y no puede hacer más amistades contigo.")
        s.add(db.Invitation(from_pet_id=pet.id, to_pet_id=other.id, status="accepted", created_at=now))
        _link(s, pet, other, now)
        return "accepted"
    sent = s.scalar(select(func.count()).select_from(db.Invitation).where(db.Invitation.from_pet_id == pet.id, db.Invitation.status == "pending", db.Invitation.created_at > now - INVITATION_TTL))
    if sent >= MAX_PENDING_SENT:
        raise pets.GameError(f"{pet.name} ya tiene {MAX_PENDING_SENT} peticiones sin responder.")
    s.add(db.Invitation(from_pet_id=pet.id, to_pet_id=other.id, status="pending", created_at=now))
    pets.log(s, pet, now, "friend", f"Pidió amistad a {other.name}.")
    notify.send(s, other.user_id, "friend", i18n.gender(f"📨 {pet.name} ({user.alias}) quiere ser {{amigo|amiga}} de {other.name}. Respóndele en la Plaza.", pet.sex), now)
    return "sent"


def respond(s: Session, user: db.User, inv_id: int, accept: bool, now: datetime) -> None:
    inv = s.get(db.Invitation, inv_id)
    to = s.get(db.Pet, inv.to_pet_id) if inv else None
    if inv is None or to is None or to.user_id != user.id or inv.status != "pending" or inv.created_at <= now - INVITATION_TTL:
        raise pets.GameError("Esa petición ya no existe.", 404)
    frm = s.get(db.Pet, inv.from_pet_id)
    if accept:
        if not can_socialize(to):
            raise pets.GameError(f"{to.name} necesita el xip para hacer vida social (Clínica).")
        inv.status = "accepted"
        _link(s, to, frm, now)
    else:
        inv.status = "declined"


def unfriend(s: Session, user: db.User, pet: db.Pet, other_id: int, now: datetime) -> None:
    inv = s.scalar(select(db.Invitation).where(db.Invitation.status == "accepted", or_(
        (db.Invitation.from_pet_id == pet.id) & (db.Invitation.to_pet_id == other_id), (db.Invitation.from_pet_id == other_id) & (db.Invitation.to_pet_id == pet.id))))
    if inv is None:
        raise pets.GameError("No sois amigas.", 404)
    other = s.get(db.Pet, other_id)
    inv.status = "ended"
    pets.log(s, pet, now, "friend", f"Dejó de ser amiga de {other.name}.".replace("amiga", "amiga" if pet.sex == "f" else "amigo"))
