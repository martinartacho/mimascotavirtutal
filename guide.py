from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select

import db
import pets


def view(s, user: db.User, now: datetime) -> dict | None:
    """First-steps helper: one step at a time, computed from what the player has already done."""
    if user.is_system or now - user.created_at > timedelta(days=pets.CFG["guide_days"]):
        return None
    adopted = bool(s.scalar(select(db.Pet.id).where(db.Pet.user_id == user.id).limit(1)))
    needs = set(s.scalars(select(db.Act.need).join(db.Pet, db.Pet.id == db.Act.pet_id).where(db.Pet.user_id == user.id, db.Act.excess.is_(False)).distinct()).all())
    step = 1 if not adopted else 2 if user.guide_bought_at is None else 3 if not set(pets.NEEDS) <= needs else 4
    return {"step": step, "of": 8, "closed": user.guide_closed_at is not None}
