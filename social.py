from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

import awards
import db


def award(s: Session, pet: db.Pet, what: str, amount: int, now: datetime) -> int:
    return awards.give(s, pet, "social", what, amount, now)
