from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import db
import pets

INVITATION_TTL = timedelta(days=7)
MAX_PENDING_SENT = 5
PLAZA_LIMIT = 100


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


def _entry(s: Session, pet: db.Pet, alias: str, now: datetime, relation: str = "none", invitation_id: int | None = None) -> dict:
    age = (now - pet.born_at).days
    return {"id": pet.id, "name": pet.name, "species": pet.species, "sex": pet.sex, "stage": pets.stage_of(age), "mood": mood(s, pet, now),
            "owner": alias, "relation": relation, "invitation_id": invitation_id}


def plaza(s: Session, user: db.User, pet: db.Pet, now: datetime) -> dict:
    pets.tick(s, pet, now)
    rel: dict[int, tuple[str, int]] = {}
    for inv in s.scalars(select(db.Invitation).where(or_(db.Invitation.from_pet_id == pet.id, db.Invitation.to_pet_id == pet.id), _alive_invitation(now))).all():
        other = inv.to_pet_id if inv.from_pet_id == pet.id else inv.from_pet_id
        rel[other] = ("friends" if inv.status == "accepted" else "sent" if inv.from_pet_id == pet.id else "received", inv.id)
    rows = s.execute(select(db.Pet, db.User.alias).join(db.User, db.User.id == db.Pet.user_id).where(
        db.Pet.user_id != user.id, db.Pet.chip_at.is_not(None), db.Pet.state.in_(("ok", "ill"))).order_by(db.Pet.id).limit(PLAZA_LIMIT)).all()
    entries = [_entry(s, p, alias, now, *rel.get(p.id, ("none", None))) for p, alias in rows]
    friends = []
    for fid in friend_ids(s, pet.id):
        fp = s.get(db.Pet, fid)
        if fp is not None and fp.state != "lost":
            friends.append(_entry(s, fp, s.get(db.User, fp.user_id).alias, now, "friends", rel.get(fid, ("", None))[1]))
    received = []
    for inv in pending_received(s, user.id, now):
        fp, tp = s.get(db.Pet, inv.from_pet_id), s.get(db.Pet, inv.to_pet_id)
        received.append({"id": inv.id, "from": _entry(s, fp, s.get(db.User, fp.user_id).alias, now, "received", inv.id), "to_pet": {"id": tp.id, "name": tp.name}})
    return {"pet": {"id": pet.id, "name": pet.name, "social": can_socialize(pet), "chipped": pet.chip_at is not None},
            "plaza": [e for e in entries if e["relation"] != "friends"], "friends": friends, "received": received}


def _link(s: Session, a: db.Pet, b: db.Pet, now: datetime) -> None:
    pets.log(s, a, now, "friend", f"Ahora es amiga de {b.name} ({s.get(db.User, b.user_id).alias}).".replace("amiga", "amiga" if a.sex == "f" else "amigo"))
    pets.log(s, b, now, "friend", f"Ahora es amiga de {a.name} ({s.get(db.User, a.user_id).alias}).".replace("amiga", "amiga" if b.sex == "f" else "amigo"))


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
            raise pets.GameError(f"{pet.name} y {other.name} ya son amigas.")
        if existing.from_pet_id == pet.id:
            raise pets.GameError("Ya le pediste la amistad: espera su respuesta.")
        existing.status = "accepted"
        _link(s, pet, other, now)
        return "accepted"
    sent = s.scalar(select(func.count()).select_from(db.Invitation).where(db.Invitation.from_pet_id == pet.id, db.Invitation.status == "pending", db.Invitation.created_at > now - INVITATION_TTL))
    if sent >= MAX_PENDING_SENT:
        raise pets.GameError(f"{pet.name} ya tiene {MAX_PENDING_SENT} peticiones sin responder.")
    s.add(db.Invitation(from_pet_id=pet.id, to_pet_id=other.id, status="pending", created_at=now))
    pets.log(s, pet, now, "friend", f"Pidió amistad a {other.name}.")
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
