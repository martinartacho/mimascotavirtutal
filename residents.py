"""Neighbourhood residents: fixed pets in the plaza so newcomers always have someone to befriend."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

import db

SHELTER_EMAIL = "protectora@system.invalid"
RESIDENTS_EMAIL = "vecindario@system.invalid"
RESIDENTS_ALIAS = "Vecindario"
MAX_FRIENDSHIPS_PER_PLAYER = 2

# (species, name, sex, condition): content, sad (low affection) or ill (indigestion)
SPEC = [
    ("cat", "Misi", "f", "content"), ("cat", "Tom", "m", "content"), ("cat", "Pelusa", "f", "sad"), ("cat", "Empachado", "m", "ill"),
    ("dog", "Fido", "m", "content"), ("dog", "Canela", "f", "content"), ("dog", "Dormilón", "m", "sad"), ("dog", "Rocco", "m", "ill"),
    ("rabbit", "Veterana", "f", "content"), ("rabbit", "Bigotes", "m", "content"), ("rabbit", "Abuelo", "m", "sad"), ("rabbit", "Copito", "f", "ill"),
]


def is_resident(s: Session, pet: db.Pet) -> bool:
    return s.scalar(select(db.User.email).where(db.User.id == pet.user_id)) == RESIDENTS_EMAIL


def setup(s: Session, password_hash: str, now: datetime) -> int:
    """Idempotent: creates the resident owner and any missing resident pet. Returns how many pets were created."""
    owner = s.scalar(select(db.User).where(db.User.email == RESIDENTS_EMAIL))
    if owner is None:
        owner = db.User(email=RESIDENTS_EMAIL, password_hash=password_hash, alias=RESIDENTS_ALIAS, ratos=0, is_system=True, created_at=now, email_verified_at=now)
        s.add(owner)
        s.flush()
    have = {(p.species, p.name) for p in s.scalars(select(db.Pet).where(db.Pet.user_id == owner.id)).all()}
    created = 0
    for species, name, sex, condition in SPEC:
        if (species, name) in have:
            continue
        s.add(db.Pet(user_id=owner.id, name=name, species=species, sex=sex, born_at=now - timedelta(days=365), state="ill" if condition == "ill" else "ok",
                     illness="indigestion" if condition == "ill" else None, state_since=now, ladder_reset_at=now, baseline_at=now, chip_at=now, licensed_at=now,
                     affection=15 if condition == "sad" else 100, affection_at=now, frozen=True))
        created += 1
    s.commit()
    return created
