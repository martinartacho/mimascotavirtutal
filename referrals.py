from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

import db
import notify
import pets

ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _stem(alias: str) -> str:
    plain = unicodedata.normalize("NFKD", alias).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z]", "", plain).upper()[:4] or "AMIGO"


def ensure_code(s: Session, user: db.User) -> str:
    if user.invite_code:
        return user.invite_code
    for _ in range(20):
        code = f"{_stem(user.alias)}-{''.join(secrets.choice(ALPHABET) for _ in range(3))}"
        if not s.scalar(select(db.User.id).where(db.User.invite_code == code)):
            user.invite_code = code
            s.commit()
            return code
    raise RuntimeError("no se pudo crear un código de amigo")


def clean(code: str | None) -> str:
    return re.sub(r"[^A-Z0-9-]", "", (code or "").strip().upper())[:12]


def inviter_for(s: Session, code: str) -> db.User | None:
    code = clean(code)
    return s.scalar(select(db.User).where(db.User.invite_code == code)) if code else None


def rewarded_count(s: Session, inviter_id: int) -> int:
    return s.scalar(select(func.count()).select_from(db.User).where(db.User.invited_by == inviter_id, db.User.invite_rewarded_at.is_not(None)))


def care_days(s: Session, user_id: int) -> int:
    days = {a.date() for a in s.scalars(select(db.Act.at).join(db.Pet, db.Pet.id == db.Act.pet_id).where(db.Pet.user_id == user_id, db.Act.excess.is_(False))).all()}
    return len(days)


def settle(s: Session, user: db.User, now: datetime, verified: bool) -> None:
    """Pays both players once the invited friend verified the email and has cared for a pet on enough different days."""
    if not user.invited_by or user.invite_rewarded_at is not None or not verified:
        return
    if care_days(s, user.id) < pets.CFG["invite_days"]:
        return
    claimed = s.execute(update(db.User).where(db.User.id == user.id, db.User.invite_rewarded_at.is_(None)).values(invite_rewarded_at=now)).rowcount
    if not claimed:
        s.rollback()
        return
    reward = pets.CFG["invite_reward"]
    inviter = s.get(db.User, user.invited_by)
    s.refresh(user)
    user.ratos += reward
    notify.send(s, user.id, "invite", f"🎁 Ya cuidas a tu mascota: +{reward} ratos por venir con un código de amigo.", now)
    if inviter is not None and rewarded_count(s, inviter.id) <= pets.CFG["invite_cap"]:
        inviter.ratos += reward
        notify.send(s, inviter.id, "invite", f"🎁 {user.alias} ya cuida a su mascota. +{reward} ratos.", now)
    s.commit()


def info(s: Session, user: db.User) -> dict:
    code = ensure_code(s, user)
    return {"code": code, "rewarded": rewarded_count(s, user.id), "cap": pets.CFG["invite_cap"], "reward": pets.CFG["invite_reward"], "days": pets.CFG["invite_days"]}
