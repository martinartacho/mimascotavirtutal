from __future__ import annotations

import time
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import db
import i18n
import notify
import pets
import plaza

clock = time.time

INVITE_TTL = timedelta(minutes=5)
ABANDON_SECONDS = 10.0
SERVE_PAUSE = 1.5
ROUND_PAUSE = 3.0
HALF_PAD = 0.13
BALL_R = 0.025
START_SPEED = 0.55
MAX_SPEED = 1.4
STEP = 0.02
MAX_CATCH_UP = 3.0


def _pair(a_id: int, b_id: int):
    return or_((db.PongGame.from_pet_id == a_id) & (db.PongGame.to_pet_id == b_id), (db.PongGame.from_pet_id == b_id) & (db.PongGame.to_pet_id == a_id))


def _serve(g: db.PongGame, t: float, pause: float) -> None:
    server_a = g.round == 1
    g.vx = ((g.id + g.pts_a + g.pts_b) % 5 - 2) * 0.12
    if server_a:
        g.ball_x, g.ball_y, g.vy = g.pad_a, 1 - BALL_R, -START_SPEED
    else:
        g.ball_x, g.ball_y, g.vy = g.pad_b, BALL_R, START_SPEED
    g.freeze_until = t + pause


def step(g: db.PongGame, h: float) -> str | None:
    """Move the ball h seconds. Returns 'a' or 'b' when that side wins the point."""
    g.ball_x += g.vx * h
    g.ball_y += g.vy * h
    if g.ball_x < 0:
        g.ball_x, g.vx = -g.ball_x, abs(g.vx)
    elif g.ball_x > 1:
        g.ball_x, g.vx = 2 - g.ball_x, -abs(g.vx)
    for side, edge, pad, going in (("a", 1.0, g.pad_a, g.vy > 0), ("b", 0.0, g.pad_b, g.vy < 0)):
        reached = g.ball_y >= edge if side == "a" else g.ball_y <= edge
        if not (going and reached):
            continue
        if abs(g.ball_x - pad) > HALF_PAD + BALL_R:
            return "b" if side == "a" else "a"
        g.ball_y = 2 * edge - g.ball_y
        g.vy = -g.vy
        speed = min(MAX_SPEED, abs(g.vy) * 1.05)
        g.vy = speed if g.vy > 0 else -speed
        g.vx = max(-0.9, min(0.9, g.vx + (g.ball_x - pad) / HALF_PAD * 0.35))
    return None


def _point(s: Session, g: db.PongGame, scorer: str, t: float, now: datetime) -> None:
    if scorer == "a":
        g.pts_a += 1
    else:
        g.pts_b += 1
    target = pets.CFG["pong_points"]
    if max(g.pts_a, g.pts_b) < target:
        _serve(g, t, SERVE_PAUSE)
        return
    if g.pts_a > g.pts_b:
        g.rounds_a += 1
    else:
        g.rounds_b += 1
    if g.round == 1:
        g.round, g.pts_a, g.pts_b = 2, 0, 0
        _serve(g, t, ROUND_PAUSE)
        return
    _close(s, g, now, walkover=None)


def advance(s: Session, g: db.PongGame, t: float, now: datetime) -> None:
    if g.status != "playing":
        return
    stale_a, stale_b = t - g.last_a > ABANDON_SECONDS, t - g.last_b > ABANDON_SECONDS
    if stale_a or stale_b:
        _close(s, g, now, walkover="both" if stale_a and stale_b else "a" if stale_a else "b")
        return
    cur = g.tick_t
    if t - cur > MAX_CATCH_UP:
        cur = t
    while cur < t and g.status == "playing":
        h = min(STEP, t - cur)
        cur += h
        if cur < g.freeze_until:
            continue
        scorer = step(g, h)
        if scorer:
            _point(s, g, scorer, cur, now)
    g.tick_t = t


def _pay(s: Session, pet: db.Pet, other: db.Pet, now: datetime, affection: int, ratos: int, text: str) -> None:
    pets.add_affection(s, pet, affection, now)
    s.get(db.User, pet.user_id).ratos += ratos
    pets.log(s, pet, now, "pong", text)
    import achievements
    achievements.check(s, pet, now)
    notify.send(s, pet.user_id, "pong", f"🏓 {text}", now)


def _close(s: Session, g: db.PongGame, now: datetime, walkover: str | None) -> None:
    g.status, g.done_at = "done", now
    pa, pb = s.get(db.Pet, g.from_pet_id), s.get(db.Pet, g.to_pet_id)
    done_before = s.scalar(select(func.count()).select_from(db.PongGame).where(
        db.PongGame.status == "done", db.PongGame.counted.is_(True), db.PongGame.done_at >= pets.day_start(now), db.PongGame.id != g.id, _pair(pa.id, pb.id)))
    full = done_before < pets.CFG["pong_free_games"]
    c = pets.CFG
    if walkover == "both":
        g.winner = "none"
        return
    if walkover:
        g.walkover, g.counted = True, True
        stayer, stayer_pet, other_pet = ("b", pb, pa) if walkover == "a" else ("a", pa, pb)
        g.winner = stayer
        gain, ratos = (c["pong_affection"], c["pong_ratos"]) if full else (0, 0)
        setattr(g, f"gain_{stayer}", gain)
        setattr(g, f"ratos_{stayer}", ratos)
        pets.log(s, other_pet, now, "pong", f"Se fue de la partida de ping-pong con {stayer_pet.name}.")
        _pay(s, stayer_pet, other_pet, now, gain, ratos, f"{other_pet.name} dejó la partida de ping-pong. {stayer_pet.name} gana: afecto +{gain}, ratos +{ratos}.")
        if full:
            __import__("social").award(s, stayer_pet, "Ping-pong", c["social_pong"], now)
        return
    g.winner = "a" if g.rounds_a > g.rounds_b else "b" if g.rounds_b > g.rounds_a else "draw"
    g.counted = g.winner != "draw"
    for side, pet, other_pet, won in (("a", pa, pb, g.rounds_a), ("b", pb, pa, g.rounds_b)):
        if full and g.winner != "draw":
            gain, ratos = c["pong_affection"], c["pong_ratos"]
            if g.winner == side:
                gain, ratos = gain + c["pong_win_affection"], ratos + c["pong_win_ratos"]
        else:
            gain, ratos = c["pong_round_affection"] * won, c["pong_round_ratos"] * won
        setattr(g, f"gain_{side}", gain)
        setattr(g, f"ratos_{side}", ratos)
        mine, theirs = (g.rounds_a, g.rounds_b) if side == "a" else (g.rounds_b, g.rounds_a)
        verdict = "Empate" if g.winner == "draw" else "Gana" if g.winner == side else "Pierde"
        _pay(s, pet, other_pet, now, gain, ratos, f"Ping-pong con {other_pet.name} ({s.get(db.User, other_pet.user_id).alias}): {verdict} {mine}-{theirs}. Afecto +{gain}, ratos +{ratos}.")
        if full and g.winner != "draw":
            __import__("social").award(s, pet, "Ping-pong", c["social_pong"], now)


def blocker(s: Session, a: db.Pet, b: db.Pet, now: datetime, t: float, must_be_online: int) -> str:
    import residents

    for p in (a, b):
        if residents.is_resident(s, p):
            return f"{p.name} es del Vecindario: solo hace amistades, no juega."
    for p in (a, b):
        if pets.on_holiday(p):
            return f"{p.name} está de vacaciones."
    for p in (a, b):
        if p.chip_at is None:
            return f"{p.name} necesita el xip."
        if p.state != "ok":
            return f"{p.name} no está en condiciones de jugar."
        if not pets.vaccinated(p, now):
            return f"{p.name} necesita la vacuna de su etapa."
    if b.id not in plaza.friend_ids(s, a.id):
        return i18n.gender_pair("No sois {amigos|amigas}.", a.sex, b.sex)
    if not plaza.owner_online(s, must_be_online, now):
        return "Su dueño no está en línea ahora mismo."
    for p in (a, b):
        if active_game(s, p.id, now, t) is not None:
            return f"{p.name} ya está en una partida."
    return ""


def active_game(s: Session, pet_id: int, now: datetime, t: float) -> db.PongGame | None:
    for g in s.scalars(select(db.PongGame).where(db.PongGame.status == "playing", or_(db.PongGame.from_pet_id == pet_id, db.PongGame.to_pet_id == pet_id))).all():
        advance(s, g, t, now)
        if g.status == "playing":
            return g
    return None


def invite(s: Session, user: db.User, pet: db.Pet, to_id: int, now: datetime, t: float) -> dict:
    pets.tick(s, pet, now)
    other = s.get(db.Pet, to_id)
    if other is None or other.user_id == user.id:
        raise pets.GameError("Esa mascota no está en la plaza.", 404)
    pets.tick(s, other, now)
    reason = blocker(s, pet, other, now, t, other.user_id)
    if reason:
        raise pets.GameError(reason)
    if s.scalar(select(func.count()).select_from(db.PongGame).where(db.PongGame.status == "pending", db.PongGame.created_at > now - INVITE_TTL, db.PongGame.from_pet_id == pet.id)):
        raise pets.GameError("Ya has invitado: espera su respuesta unos minutos.")
    g = db.PongGame(from_pet_id=pet.id, to_pet_id=other.id, status="pending", created_at=now)
    s.add(g)
    s.flush()
    notify.send(s, other.user_id, "pong", f"🏓 {pet.name} ({user.alias}) te invita a una partida de ping-pong con {other.name}. Tienes 5 minutos.", now)
    return {"id": g.id}


def pending(s: Session, user_id: int, now: datetime) -> list[dict]:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    out = []
    for g in s.scalars(select(db.PongGame).where(db.PongGame.status == "pending", db.PongGame.created_at > now - INVITE_TTL, db.PongGame.to_pet_id.in_(mine)).order_by(db.PongGame.id)).all():
        fp, tp = s.get(db.Pet, g.from_pet_id), s.get(db.Pet, g.to_pet_id)
        out.append({"id": g.id, "from": {"name": fp.name, "species": fp.species, "owner": s.get(db.User, fp.user_id).alias}, "to_pet": {"id": tp.id, "name": tp.name},
                    "seconds_left": int((g.created_at + INVITE_TTL - now).total_seconds())})
    return out


def playing_id(s: Session, user_id: int) -> int | None:
    mine = select(db.Pet.id).where(db.Pet.user_id == user_id)
    return s.scalar(select(db.PongGame.id).where(db.PongGame.status == "playing", or_(db.PongGame.from_pet_id.in_(mine), db.PongGame.to_pet_id.in_(mine))).order_by(db.PongGame.id.desc()))


def answer(s: Session, user: db.User, game_id: int, accept: bool, now: datetime, t: float) -> dict:
    g = s.get(db.PongGame, game_id)
    to = s.get(db.Pet, g.to_pet_id) if g else None
    if g is None or to is None or to.user_id != user.id or g.status != "pending" or g.created_at <= now - INVITE_TTL:
        raise pets.GameError("Esa invitación ya no existe.", 404)
    if not accept:
        g.status = "declined"
        return {"id": g.id}
    frm = s.get(db.Pet, g.from_pet_id)
    pets.tick(s, frm, now)
    pets.tick(s, to, now)
    reason = blocker(s, frm, to, now, t, frm.user_id)
    if reason:
        raise pets.GameError(reason)
    g.status, g.round = "playing", 1
    g.pad_a = g.pad_b = 0.5
    g.tick_t = g.last_a = g.last_b = t
    _serve(g, t, ROUND_PAUSE)
    notify.send(s, frm.user_id, "pong", f"🏓 {to.name} ({user.alias}) aceptó el ping-pong. ¡Entra a jugar!", now, force_push=True)
    return {"id": g.id}


def side_of(s: Session, user: db.User, g: db.PongGame) -> str:
    if s.get(db.Pet, g.from_pet_id).user_id == user.id:
        return "a"
    if s.get(db.Pet, g.to_pet_id).user_id == user.id:
        return "b"
    raise pets.GameError("Esa partida no es tuya.", 404)


def move(s: Session, user: db.User, game_id: int, x: float | None, now: datetime, t: float) -> dict:
    g = s.get(db.PongGame, game_id)
    if g is None:
        raise pets.GameError("Esa partida no existe.", 404)
    side = side_of(s, user, g)
    if g.status == "playing":
        if x is not None:
            pad = min(1.0, max(0.0, x if side == "a" else 1 - x))
            setattr(g, f"pad_{side}", pad)
        setattr(g, f"last_{side}", t)
        advance(s, g, t, now)
    return view(s, g, side, t)


def view(s: Session, g: db.PongGame, side: str, t: float) -> dict:
    pa, pb = s.get(db.Pet, g.from_pet_id), s.get(db.Pet, g.to_pet_id)
    mine, theirs = (pa, pb) if side == "a" else (pb, pa)
    me_is_a = side == "a"
    flip = (lambda v: v) if me_is_a else (lambda v: 1 - v)
    pts = (g.pts_a, g.pts_b) if me_is_a else (g.pts_b, g.pts_a)
    rounds = (g.rounds_a, g.rounds_b) if me_is_a else (g.rounds_b, g.rounds_a)
    out = {"id": g.id, "status": g.status, "round": g.round, "target": pets.CFG["pong_points"], "me": mine.name, "opp": theirs.name, "points": {"me": pts[0], "opp": pts[1]},
           "rounds": {"me": rounds[0], "opp": rounds[1]}, "serving": (g.round == 1) == me_is_a,
           "ball": {"x": round(flip(g.ball_x), 4), "y": round(flip(g.ball_y), 4)}, "pad": {"me": round(flip(g.pad_a if me_is_a else g.pad_b), 4), "opp": round(flip(g.pad_b if me_is_a else g.pad_a), 4)},
           "me_id": mine.id, "opp_id": theirs.id, "v": {"x": round(g.vx if me_is_a else -g.vx, 4), "y": round(g.vy if me_is_a else -g.vy, 4)}, "half": HALF_PAD, "r": BALL_R, "freeze": round(max(0.0, g.freeze_until - t), 2)}
    if g.status == "done":
        won = g.winner
        out["result"] = {"winner": "none" if won == "none" else "draw" if won == "draw" else "me" if won == side else "opp", "walkover": bool(g.walkover),
                         "gain": g.gain_a if me_is_a else g.gain_b, "ratos": g.ratos_a if me_is_a else g.ratos_b, "counted": bool(g.counted)}
    return out
