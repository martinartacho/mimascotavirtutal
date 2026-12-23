from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

import db
import pets

ICONS = {
    "order_sit": "🎓", "order_paw": "🎓", "order_stay": "🎓", "order_come": "🎓", "diploma": "🎓",
    "affection_100": "💗", "pong_win_1": "🏓", "pong_win_10": "🏓", "acc_1": "🎀", "acc_2": "🎀",
    "friend_1": "🤝", "friend_5": "🤝", "home_30": "🏠", "home_100": "🏠", "home_365": "🏠",
}
NEWS_DAYS = 60
NEWS_MAX = 20
MEDALS = 3
BACKFILL_FLAG = "achievements_backfill"


def has(s: Session, pet_id: int, key: str) -> bool:
    return s.get(db.Achievement, (pet_id, key)) is not None


def eligible(s: Session, pet: db.Pet) -> bool:
    import residents

    return not residents.is_resident(s, pet)


def grant(s: Session, pet: db.Pet, key: str, at: datetime) -> bool:
    if has(s, pet.id, key) or not eligible(s, pet):
        return False
    s.add(db.Achievement(pet_id=pet.id, key=key, at=at))
    return True


def _home_days(s: Session, pet: db.Pet, now: datetime) -> int:
    since = s.scalar(select(func.max(db.Event.at)).where(db.Event.pet_id == pet.id, db.Event.kind == "adopted")) or pet.baseline_at
    return max(0, (now - since).days)


def reached(s: Session, pet: db.Pet, now: datetime, have: set[str]) -> list[str]:
    import plaza

    out: list[str] = []
    if not {"order_sit", "order_paw", "order_stay", "order_come"} <= have:
        out += [f"order_{r.skill}" for r in s.scalars(select(db.SchoolSkill).where(db.SchoolSkill.pet_id == pet.id)).all() if r.learned_at]
    if pet.diploma_at is not None:
        out.append("diploma")
    if "affection_100" not in have and round(pets.affection_now(s, pet, now)) >= 100:
        out.append("affection_100")
    if not {"pong_win_1", "pong_win_10"} <= have:
        wins = s.scalar(select(func.count()).select_from(db.PongGame).where(db.PongGame.status == "done", db.PongGame.counted.is_(True), or_(
            (db.PongGame.from_pet_id == pet.id) & (db.PongGame.winner == "a"), (db.PongGame.to_pet_id == pet.id) & (db.PongGame.winner == "b"))))
        out += [k for k, n in (("pong_win_1", 1), ("pong_win_10", 10)) if wins >= n]
    on = len(pets.worn(pet))
    out += [k for k, n in (("acc_1", 1), ("acc_2", 2)) if on >= n]
    if not {"friend_1", "friend_5"} <= have:
        friends = plaza.friends_count(s, pet.id)
        out += [k for k, n in (("friend_1", 1), ("friend_5", 5)) if friends >= n]
    if not {"home_30", "home_100", "home_365"} <= have:
        days = _home_days(s, pet, now)
        out += [k for k, n in (("home_30", 30), ("home_100", 100), ("home_365", 365)) if days >= n]
    return out


def check(s: Session, pet: db.Pet, now: datetime, at: datetime | None = None) -> None:
    if not eligible(s, pet):
        return
    have = set(s.scalars(select(db.Achievement.key).where(db.Achievement.pet_id == pet.id)).all())
    for key in reached(s, pet, now, have):
        if key not in have:
            s.add(db.Achievement(pet_id=pet.id, key=key, at=at or now))
            have.add(key)
    s.flush()


def purge_residents(s: Session) -> None:
    import residents

    ids = select(db.Pet.id).join(db.User, db.User.id == db.Pet.user_id).where(db.User.email == residents.RESIDENTS_EMAIL)
    s.execute(delete(db.Achievement).where(db.Achievement.pet_id.in_(ids)))
    s.commit()


def backfill(s: Session, now: datetime) -> None:
    purge_residents(s)
    if s.get(db.Kv, BACKFILL_FLAG) is not None:
        return
    old = now - timedelta(days=NEWS_DAYS + 40)
    for pet in s.scalars(select(db.Pet).where(db.Pet.state.in_(("ok", "ill")))).all():
        check(s, pet, now, at=old)
    s.merge(db.Kv(key=BACKFILL_FLAG, value="1"))
    s.commit()


def medals(s: Session, ids: list[int]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    if not ids:
        return out
    for pet_id, key in s.execute(select(db.Achievement.pet_id, db.Achievement.key).where(db.Achievement.pet_id.in_(ids)).order_by(db.Achievement.at.desc(), db.Achievement.key)).all():
        if len(out.setdefault(pet_id, [])) < MEDALS:
            out[pet_id].append(key)
    return out


def news(s: Session, user: db.User, now: datetime) -> list[dict]:
    import residents

    rows = s.execute(select(db.Achievement, db.Pet, db.User.alias).join(db.Pet, db.Pet.id == db.Achievement.pet_id).join(db.User, db.User.id == db.Pet.user_id).where(
        db.Achievement.at > now - timedelta(days=NEWS_DAYS), db.Pet.chip_at.is_not(None), db.Pet.state.in_(("ok", "ill")), db.User.email.not_in((residents.SHELTER_EMAIL, residents.RESIDENTS_EMAIL))
    ).order_by(db.Achievement.at.desc(), db.Achievement.key).limit(NEWS_MAX)).all()
    return [{"pet": p.name, "species": p.species, "owner": alias, "key": a.key, "minutes": max(0, int((now - a.at).total_seconds() // 60)), "mine": p.user_id == user.id} for a, p, alias in rows]
