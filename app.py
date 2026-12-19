from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

import db
import pets

STATIC = Path(__file__).parent / "static"
MAX_PETS = 3


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return salt.hex() + "$" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def check_password(password: str, stored: str) -> bool:
    salt, _, digest = stored.partition("$")
    probe = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(probe, digest)


class Credentials(BaseModel):
    email: str
    password: str
    alias: str = ""


class NewPet(BaseModel):
    name: str
    species: str


class Advance(BaseModel):
    hours: float


def create_app(engine=None, secret: str | None = None) -> FastAPI:
    engine = engine or db.make_engine(os.environ.get("MASCOTAS2_DB_URL", "mysql+pymysql://root@127.0.0.1:3306/mascotas2"))
    Session_ = db.make_session_factory(engine)
    app = FastAPI(title="Mascotas 2")
    app.add_middleware(SessionMiddleware, secret_key=secret or os.environ.get("MASCOTAS2_SECRET") or secrets.token_hex(24), max_age=60 * 60 * 24 * 30)

    def session():
        with Session_() as s:
            yield s

    def offset(s: Session) -> timedelta:
        row = s.get(db.Kv, "clock_offset_h")
        return timedelta(hours=float(row.value)) if row else timedelta(0)

    def now_(s: Session) -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None) + offset(s)

    def me(request: Request, s: Session) -> db.User:
        user = s.get(db.User, request.session.get("uid") or 0)
        if user is None:
            raise HTTPException(401, "entra con tu cuenta")
        return user

    def pet_of(request: Request, s: Session, pet_id: int) -> tuple[db.User, db.Pet]:
        user = me(request, s)
        pet = s.get(db.Pet, pet_id)
        if pet is None or pet.user_id != user.id:
            raise HTTPException(404, "mascota no encontrada")
        return user, pet

    def guarded(fn):
        try:
            return fn()
        except pets.GameError as e:
            raise HTTPException(e.status, str(e))

    def state(s: Session, user: db.User) -> dict:
        now = now_(s)
        rows = s.scalars(select(db.Pet).where(db.Pet.user_id == user.id).order_by(db.Pet.id)).all()
        shown = [pets.view(s, p, now) for p in rows]
        s.commit()
        return {"email": user.email, "alias": user.alias, "ratos": user.ratos, "pets": shown}

    @app.post("/api/register", status_code=201)
    def register(body: Credentials, request: Request, s: Session = Depends(session)):
        email = body.email.strip().lower()
        if "@" not in email or len(body.password) < 8 or not 3 <= len(body.alias.strip()) <= 20:
            raise HTTPException(422, "correo válido, contraseña de 8 o más y alias de 3 a 20 letras")
        user = db.User(email=email, password_hash=hash_password(body.password), alias=body.alias.strip(), created_at=now_(s))
        s.add(user)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "ese correo ya está registrado")
        request.session["uid"] = user.id
        return {"ok": True}

    @app.post("/api/login")
    def login(body: Credentials, request: Request, s: Session = Depends(session)):
        user = s.scalar(select(db.User).where(db.User.email == body.email.strip().lower()))
        if user is None or not check_password(body.password, user.password_hash):
            raise HTTPException(401, "correo o contraseña incorrectos")
        request.session["uid"] = user.id
        return {"ok": True}

    @app.post("/api/logout")
    def logout(request: Request):
        request.session.clear()
        return {"ok": True}

    @app.get("/api/state")
    def get_state(request: Request, s: Session = Depends(session)):
        return state(s, me(request, s))

    @app.post("/api/pets", status_code=201)
    def adopt(body: NewPet, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        name = body.name.strip()
        if body.species not in pets.SPECIES or not 1 <= len(name) <= 20:
            raise HTTPException(422, "elige especie y un nombre de 1 a 20 letras")
        alive = s.scalars(select(db.Pet).where(db.Pet.user_id == user.id, db.Pet.state != "lost")).all()
        if len(alive) >= MAX_PETS:
            raise HTTPException(409, f"puedes tener hasta {MAX_PETS} mascotas")
        now = now_(s)
        s.add(db.Pet(user_id=user.id, name=name, species=body.species, born_at=now, state="ok", state_since=now, ladder_reset_at=now, baseline_at=now))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/act/{need}")
    def do_act(pet_id: int, need: str, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = guarded(lambda: pets.act(s, user, pet, need, now_(s)))
        s.commit()
        return {**result, **state(s, user)}

    def simple(name: str):
        def endpoint(pet_id: int, request: Request, s: Session = Depends(session)):
            user, pet = pet_of(request, s, pet_id)
            guarded(lambda: getattr(pets, name)(s, user, pet, now_(s)))
            s.commit()
            return state(s, user)
        endpoint.__name__ = name
        app.post(f"/api/pets/{{pet_id}}/{name}")(endpoint)

    for action in ("treat", "discharge", "reclaim"):
        simple(action)

    if os.environ.get("MASCOTAS2_DEV_TOOLS") == "1":
        dev_email = "dev@local.test"

        @app.get("/api/dev")
        def dev_info(s: Session = Depends(session)):
            return {"enabled": True, "offset_h": offset(s).total_seconds() / 3600}

        @app.post("/api/dev/login")
        def dev_login(request: Request, s: Session = Depends(session)):
            user = s.scalar(select(db.User).where(db.User.email == dev_email))
            if user is None:
                user = db.User(email=dev_email, password_hash=hash_password(secrets.token_urlsafe(16)), alias="probador", created_at=now_(s))
                s.add(user)
                s.commit()
            request.session["uid"] = user.id
            return {"ok": True}

        @app.post("/api/dev/advance")
        def dev_advance(body: Advance, s: Session = Depends(session)):
            row = s.get(db.Kv, "clock_offset_h") or db.Kv(key="clock_offset_h", value="0")
            row.value = str(float(row.value) + body.hours)
            s.merge(row)
            s.commit()
            return {"offset_h": float(row.value)}

        @app.post("/api/dev/reset")
        def dev_reset(request: Request, s: Session = Depends(session)):
            user = me(request, s)
            for p in s.scalars(select(db.Pet).where(db.Pet.user_id == user.id)).all():
                s.execute(db.Act.__table__.delete().where(db.Act.pet_id == p.id))
                s.delete(p)
            user.ratos = 30
            s.merge(db.Kv(key="clock_offset_h", value="0"))
            s.commit()
            return state(s, user)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
