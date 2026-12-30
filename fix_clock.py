"""One-off: bring the game clock back to real time (offset 0) without hurting any pet.

Everything stored in game time is up to `offset` hours ahead of the real clock. Rules:
  - care clocks and history (clamp): a date in the future of the real clock becomes "now"; older dates stay.
    With the clock moving back, idle times can only shrink, never grow.
  - cooldowns that must keep the same real instant (last_pay_at) and scheduled outbreaks: shift back by `offset`.
  - pets that were left alone for 48 h or more (the reminders never reached their owners because of this very
    clock) get a fresh care clock and at least 60 affection, so nobody pays for the bug.
  - real-clock tables (activity_log, usage_day, messages, auth_tokens) are not touched.

Usage:  python fix_clock.py            (dry run, prints what would change)
        python fix_clock.py --apply
Database: MASCOTAS2_DB_URL (default: local mascotas2).
"""
from __future__ import annotations

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

import db
import pets

CLAMP = {
    "achievements": ["at"], "acts": ["at"], "events": ["at"], "invitations": ["created_at"],
    "meetings": ["created_at", "done_at"], "notifications": ["at", "read_at"], "pong_games": ["created_at", "done_at"],
    "school_skills": ["learned_at"],
    "pets": ["affection_at", "baseline_at", "born_at", "chip_at", "diploma_at", "groomed_at", "ladder_reset_at", "licensed_at",
             "pause_ended_at", "pause_until", "reminded_at", "schooled_at", "state_since", "vaccine_at"],
    "users": ["adopt_reminded_at", "created_at", "email_verified_at", "guide_bought_at", "guide_closed_at", "invite_rewarded_at", "last_seen_at"],
}
SHIFT = {"users": ["last_pay_at"], "outbreaks": ["starts_at"]}


def compensate(engine, now: datetime) -> None:
    from sqlalchemy import select

    factory = db.make_session_factory(engine)
    with factory() as s:
        rows = s.execute(select(db.Pet, db.User).join(db.User, db.User.id == db.Pet.user_id).where(db.User.is_system.is_(False), db.Pet.state == "ok", db.Pet.frozen.is_(False), db.Pet.pause_until.is_(None))).all()
        for pet, user in rows:
            idle = now - min(pets._last_care(s, pet, n) for n in pets.NEEDS)
            if idle < pets.VERY_LATE:
                continue
            aff = round(pets.affection_now(s, pet, now))
            pet.baseline_at = now
            pet.affection, pet.affection_at = max(aff, 60), now
            pet.reminded_at = None
            print(f"  compensar {pet.name} (#{pet.id}): sin atender {idle.total_seconds() / 3600:.0f} h, cariño {aff} -> {pet.affection}")
        s.commit()


def repair_retroactive(engine, now: datetime) -> None:
    """A pet adopted after an outbreak was infected retroactively (illness dated before its adoption). Heal it."""
    from sqlalchemy import func, select

    factory = db.make_session_factory(engine)
    with factory() as s:
        for pet in s.scalars(select(db.Pet).where(db.Pet.state.in_(("ill", "clinic")), db.Pet.illness.in_(("virus", "epidemic")))).all():
            ill_at = s.scalar(select(func.max(db.Event.at)).where(db.Event.pet_id == pet.id, db.Event.kind == "ill"))
            adopted_at = s.scalar(select(func.max(db.Event.at)).where(db.Event.pet_id == pet.id, db.Event.kind == "adopted"))
            if ill_at is None or adopted_at is None or ill_at >= adopted_at:
                continue
            pet.state, pet.illness, pet.state_since, pet.baseline_at, pet.ladder_reset_at = "ok", None, now, now, now
            pet.affection, pet.affection_at = max(round(pets.affection_now(s, pet, now)), 60), now
            pets.skip_past_outbreaks(s, pet, now)
            print(f"  curar contagio retroactivo {pet.name} (#{pet.id}): enfermó el {ill_at} y fue adoptada el {adopted_at}")
        s.commit()


def main(apply: bool) -> None:
    url = os.environ.get("MASCOTAS2_DB_URL", "mysql+pymysql://root@127.0.0.1:3306/mascotas2")
    engine = db.make_engine(url)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    with engine.begin() as c:
        row = c.execute(text("SELECT value FROM kv WHERE `key`='clock_offset_h'")).first()
        hours = float(row[0]) if row else 0.0
        print(f"BD: {url.rsplit('/', 1)[-1]} · ahora real {now} · desfase {hours} h · {'APLICAR' if apply else 'solo simulación'}")
        if hours == 0:
            print("El desfase ya es 0: nada que hacer.")
            return
        shift = timedelta(hours=hours)
        for table, cols in CLAMP.items():
            for col in cols:
                n = c.execute(text(f"SELECT COUNT(*) FROM `{table}` WHERE `{col}` > :n"), {"n": now}).scalar()
                if n:
                    print(f"  recortar {table}.{col}: {n} filas")
                    if apply:
                        c.execute(text(f"UPDATE `{table}` SET `{col}` = :n WHERE `{col}` > :n"), {"n": now})
        for table, cols in SHIFT.items():
            for col in cols:
                n = c.execute(text(f"SELECT COUNT(*) FROM `{table}` WHERE `{col}` > :n"), {"n": now}).scalar()
                if n:
                    print(f"  retroceder {hours:g} h {table}.{col}: {n} filas")
                    if apply:
                        c.execute(text(f"UPDATE `{table}` SET `{col}` = `{col}` - INTERVAL :h SECOND WHERE `{col}` > :n"), {"n": now, "h": int(shift.total_seconds())})
        for key, value in c.execute(text("SELECT `key`, value FROM kv WHERE `key` LIKE 'chat_text:%'")).all():
            try:
                when = datetime.fromisoformat(value)
            except ValueError:
                continue
            if when > now:
                print(f"  recortar kv {key}")
                if apply:
                    c.execute(text("UPDATE kv SET value=:v WHERE `key`=:k"), {"v": now.isoformat(), "k": key})
        if apply:
            c.execute(text("UPDATE kv SET value='0' WHERE `key`='clock_offset_h'"))
            print("clock_offset_h = 0")
    if apply:
        compensate(engine, now)
        repair_retroactive(engine, now)
    if not apply:
        print("La compensación de mascotas descuidadas se calcula al aplicar.")
        print("Simulación terminada. Nada se ha cambiado. Repite con --apply.")


if __name__ == "__main__":
    main("--apply" in sys.argv)
