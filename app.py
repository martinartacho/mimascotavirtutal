from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

import db
import i18n
import pets
import notify
import plaza
import pong
import rules
import wardrobe
import push
import shop

STATIC = Path(__file__).parent / "static"
MAX_PETS = 3


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return salt.hex() + "$" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def check_password(password: str, stored: str) -> bool:
    salt, _, digest = stored.partition("$")
    probe = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(probe, digest)


def rules_html(lang: str = "es") -> str:
    return rules.render(lang)


class Credentials(BaseModel):
    email: str
    password: str
    alias: str = ""


class NewPet(BaseModel):
    name: str
    species: str
    sex: str = "f"
    age: str = "cria"


class Cart(BaseModel):
    items: dict[str, int]


class Emergency(BaseModel):
    pet_id: int
    need: str


class Give(BaseModel):
    item: str


class SettingEdit(BaseModel):
    key: str
    value: int


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscription(BaseModel):
    endpoint: str
    keys: PushKeys


class PushEndpoint(BaseModel):
    endpoint: str


class PlazaTarget(BaseModel):
    to: int


class WardrobeItem(BaseModel):
    item: str


class PongMove(BaseModel):
    x: float | None = None


class BallResult(BaseModel):
    hits: int


class Advance(BaseModel):
    hours: float


def create_app(engine=None, secret: str | None = None) -> FastAPI:
    engine = engine or db.make_engine(os.environ.get("MASCOTAS2_DB_URL", "mysql+pymysql://root@127.0.0.1:3306/mascotas2"))
    Session_ = db.make_session_factory(engine)
    push.configure(Session_)
    app = FastAPI(title="Mascotas 2")
    with Session_() as boot:
        pets.backfill_diary(boot)
        pets.load_settings(boot)
    app.add_middleware(SessionMiddleware, secret_key=secret or os.environ.get("MASCOTAS2_SECRET") or secrets.token_hex(24), max_age=60 * 60 * 24 * 30)

    @app.middleware("http")
    async def translate_json(request: Request, call_next):
        response = await call_next(request)
        lang = i18n.clean(request.headers.get("x-lang"))
        path = request.url.path
        if lang == "es" or not path.startswith("/api/") or path.endswith("/move") or "json" not in response.headers.get("content-type", ""):
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])
        out = Response(json.dumps(i18n.tr_json(json.loads(body), lang), ensure_ascii=False).encode(), status_code=response.status_code, media_type="application/json")
        for k, v in response.raw_headers:
            if k.lower() not in (b"content-length", b"content-type"):
                out.raw_headers.append((k, v))
        return out

    def session():
        with Session_() as s:
            yield s

    def offset(s: Session) -> timedelta:
        row = s.get(db.Kv, "clock_offset_h")
        return timedelta(hours=float(row.value)) if row else timedelta(0)

    def now_(s: Session) -> datetime:
        return (datetime.now(timezone.utc).replace(tzinfo=None) + offset(s)).replace(microsecond=0)

    def me(request: Request, s: Session) -> db.User:
        user = s.get(db.User, request.session.get("uid") or 0)
        if user is None:
            raise HTTPException(401, "entra con tu cuenta")
        lang = request.headers.get("x-lang")
        if lang in i18n.LANGS and user.lang != lang:
            user.lang = lang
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

    def adoption_status(shown: list[dict]) -> dict:
        alive = [p for p in shown if p["state"] != "lost"]
        if len(alive) >= MAX_PETS:
            return {"allowed": False, "reason": f"Ya tienes {MAX_PETS} mascotas."}
        unlicensed = [p for p in alive if p["state"] in ("ok", "ill", "clinic") and not p["licensed"]]
        if alive and unlicensed:
            return {"allowed": False, "reason": f"Para adoptar otra mascota, {unlicensed[0]['name']} necesita la licencia (en 🏥 Clínica)."}
        young = [p for p in alive if p["stage"] != "adulto"]
        if young:
            p = max(young, key=lambda x: x["adult_in_days"])
            return {"allowed": False, "reason": f"Podrás adoptar otra cuando {p['name']} sea adulto (en {p['adult_in_days']} días)."}
        return {"allowed": True, "reason": ""}

    def state(s: Session, user: db.User) -> dict:
        now = now_(s)
        if user.last_pay_at is None:
            user.last_pay_at = now
        user.last_seen_at = now
        rows = s.scalars(select(db.Pet).where(db.Pet.user_id == user.id).order_by(db.Pet.id)).all()
        shown = [pets.view(s, p, now) for p in rows]
        s.commit()
        outbreak = pets.current_outbreak(s, now)
        s.commit()
        living = [p["species"] for p in shown if p["state"] in ("ok", "ill")]
        return {"email": user.email, "alias": user.alias, "ratos": user.ratos, "pets": shown, "adoption": adoption_status(shown),
                "pantry": shop.pantry_status(s, user.id, living),
                "pay": pets.pay_status(user, now), "admin": bool(user.is_admin), "tester": bool(user.is_tester), "clock_offset_h": round(offset(s).total_seconds() / 3600, 2) if user.is_tester else 0, "outbreak": outbreak, "plaza_pending": len(plaza.pending_received(s, user.id, now)), "meet_invites": plaza.pending_meetings(s, user.id, now), "pong_invites": pong.pending(s, user.id, now), "pong_game": pong.playing_id(s, user.id), "unread": notify.unread(s, user.id)}

    def admin_user(request: Request, s: Session) -> db.User:
        user = me(request, s)
        if not user.is_admin:
            raise HTTPException(403, "solo para administradores")
        return user

    @app.get("/api/shop")
    def shop_view(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        owned = {p.species for p in s.scalars(select(db.Pet).where(db.Pet.user_id == user.id, db.Pet.state != "lost")).all()}
        stock = shop.get(s, user.id)
        return {"ratos": user.ratos, "emergency_price": pets.CFG["emergency_price"], "aisles": shop.catalog(owned),
                "pantry": [{"item": k, "label": shop.label(k), "icon": shop.STOCK_ICON.get(k, "📦"), "qty": v} for k, v in sorted(stock.items()) if not k.startswith("med:")]}

    @app.post("/api/shop/checkout")
    def shop_checkout(body: Cart, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        out = guarded(lambda: shop.checkout(s, user, body.items))
        s.commit()
        return out

    @app.post("/api/shop/emergency")
    def shop_emergency(body: Emergency, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, body.pet_id)
        out = guarded(lambda: shop.emergency(s, user, body.need, pet.species))
        s.commit()
        return out

    @app.post("/api/pets/{pet_id}/give")
    def give_item(pet_id: int, body: Give, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        name = guarded(lambda: pets.give(s, user, pet, body.item, now_(s)))
        s.commit()
        return {"item": name, **state(s, user)}

    @app.post("/api/pay")
    def claim(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        got = guarded(lambda: pets.claim_pay(user, now_(s)))
        s.commit()
        return {"got": got, **state(s, user)}

    @app.get("/api/admin/settings")
    def admin_settings(request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        return {"settings": pets.settings_list()}

    @app.patch("/api/admin/settings")
    def admin_setting(body: SettingEdit, request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        guarded(lambda: pets.save_setting(s, body.key, body.value))
        s.commit()
        return {"settings": pets.settings_list()}

    @app.get("/api/adoption")
    def adoption_catalog():
        return {
            "species": [{"key": k, "name": v.capitalize(), "text": pets.SPECIES_TEXT[k], "targets": pets.TARGETS[k]} for k, v in pets.SPECIES.items()],
            "sexes": [{"key": k, "name": v.capitalize()} for k, v in pets.SEX_NAME.items()],
            "ages": [{"key": k, "name": pets.AGE_NAME[k], "days": d, "adult_in": max(0, pets.ADULT_DAYS - d)} for k, d in pets.AGES.items()],
            "adult_days": pets.ADULT_DAYS,
        }

    @app.post("/api/register", status_code=201)
    def register(body: Credentials, request: Request, s: Session = Depends(session)):
        email = body.email.strip().lower()
        if "@" not in email or len(body.password) < 8 or not 3 <= len(body.alias.strip()) <= 20:
            raise HTTPException(422, "correo válido, contraseña de 8 o más y alias de 3 a 20 letras")
        user = db.User(email=email, password_hash=hash_password(body.password), alias=body.alias.strip(), created_at=now_(s), ratos=pets.CFG["start_ratos"], last_pay_at=now_(s))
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
        if body.species not in pets.SPECIES or body.sex not in pets.SEX_NAME or body.age not in pets.AGES or not 1 <= len(name) <= 20:
            raise HTTPException(422, "elige especie, sexo, edad y un nombre de 1 a 20 letras")
        current = state(s, user)["adoption"]
        if not current["allowed"]:
            raise HTTPException(409, current["reason"])
        now = now_(s)
        pet = db.Pet(user_id=user.id, name=name, species=body.species, sex=body.sex, born_at=now - timedelta(days=pets.AGES[body.age]),
                     state="ok", state_since=now, ladder_reset_at=now, baseline_at=now, affection=60, affection_at=now)
        s.add(pet)
        s.flush()
        pets.log(s, pet, now, "adopted", f"Adoptada: {pets.SPECIES[body.species]} {pets.SEX_NAME[body.sex]}, {pets.AGE_NAME[body.age].lower()}.")
        welcome = 0
        if not s.scalar(select(func.count()).select_from(db.Pet).where(db.Pet.user_id == user.id, db.Pet.id != pet.id)):
            welcome = pets.CFG["pay_weekly"]
            user.ratos += welcome
            user.last_pay_at = now
            pets.log(s, pet, now, "pay", f"Primera paga por adoptar: +{welcome} ratos.")
        s.commit()
        return {**state(s, user), "welcome_pay": welcome}

    @app.get("/api/pets/{pet_id}/diary")
    def get_diary(pet_id: int, request: Request, s: Session = Depends(session)):
        _, pet = pet_of(request, s, pet_id)
        entries = pets.diary(s, pet, now_(s))
        s.commit()
        return {"name": pet.name, "entries": entries}

    @app.post("/api/pets/{pet_id}/love/{kind}")
    def do_love(pet_id: int, kind: str, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = guarded(lambda: pets.love(s, user, pet, kind, now_(s)))
        s.commit()
        return {**result, **state(s, user)}

    @app.get("/api/pets/{pet_id}/plaza")
    def plaza_view(pet_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        data = guarded(lambda: plaza.plaza(s, user, pet, now_(s)))
        s.commit()
        return data

    @app.post("/api/pets/{pet_id}/plaza/invite")
    def plaza_invite(pet_id: int, body: PlazaTarget, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = guarded(lambda: plaza.invite(s, user, pet, body.to, now_(s)))
        s.commit()
        return {"result": result, **state(s, user)}

    @app.post("/api/pets/{pet_id}/plaza/unfriend")
    def plaza_unfriend(pet_id: int, body: PlazaTarget, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        guarded(lambda: plaza.unfriend(s, user, pet, body.to, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/test/advance")
    def test_advance(body: Advance, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        if not user.is_tester:
            raise HTTPException(403, "solo para cuentas de prueba")
        if not 0 < body.hours <= 24 * 14:
            raise HTTPException(422, "de 0 a 14 días")
        row = s.get(db.Kv, "clock_offset_h") or db.Kv(key="clock_offset_h", value="0")
        row.value = str(float(row.value) + body.hours)
        s.merge(row)
        s.commit()
        return state(s, user)

    @app.post("/api/test/ping")
    def test_ping(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        if not user.is_tester:
            raise HTTPException(403, "solo para cuentas de prueba")
        others = s.scalars(select(db.User).where(db.User.is_tester.is_(True), db.User.id != user.id)).all()
        if not others:
            raise HTTPException(409, "no hay otro jugador de prueba")
        now = now_(s)
        for other in others:
            notify.send(s, other.id, "test", f"🧪 Aviso de prueba de {user.alias}.", now, force_push=True)
        s.commit()
        return {"sent": len(others)}

    @app.get("/api/push/config")
    def push_config(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        cfg = push.config()
        return {"enabled": cfg is not None, "key": cfg["public"] if cfg else "", "devices": push.count(s, user.id)}

    @app.post("/api/push/subscribe")
    def push_subscribe(body: PushSubscription, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        if push.config() is None:
            raise HTTPException(409, "los avisos al móvil no están activados en el servidor")
        try:
            push.subscribe(s, user.id, body.endpoint, body.keys.p256dh, body.keys.auth, request.headers.get("user-agent", ""))
        except push.PushError as e:
            raise HTTPException(422, str(e))
        s.commit()
        return {"devices": push.count(s, user.id)}

    @app.post("/api/push/unsubscribe")
    def push_unsubscribe(body: PushEndpoint, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        push.unsubscribe(s, user.id, body.endpoint)
        s.commit()
        return {"devices": push.count(s, user.id)}

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest():
        icons = [{"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
                 {"src": "/static/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]
        body = {"name": "Mascotas 2", "short_name": "Mascotas", "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#f4f1ea", "theme_color": "#2e7d5b", "lang": "es", "icons": icons}
        return JSONResponse(body, media_type="application/manifest+json")

    @app.get("/sw.js", include_in_schema=False)
    def service_worker():
        return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    @app.get("/api/notifications")
    def notifications(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        return {"items": notify.listing(s, user.id), "unread": notify.unread(s, user.id)}

    @app.post("/api/notifications/read")
    def notifications_read(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        notify.mark_read(s, user.id, now_(s))
        s.commit()
        return {"items": notify.listing(s, user.id), "unread": 0}

    @app.post("/api/pets/{pet_id}/meet/{kind}")
    def plaza_meet(pet_id: int, kind: str, body: PlazaTarget, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = guarded(lambda: plaza.meet(s, user, pet, body.to, kind, now_(s)))
        s.commit()
        return {**result, **state(s, user)}

    @app.get("/api/pets/{pet_id}/wardrobe")
    def wardrobe_list(pet_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = wardrobe.listing(s, user, pet, now_(s))
        s.commit()
        return result

    @app.post("/api/pets/{pet_id}/wear")
    def wardrobe_wear(pet_id: int, body: WardrobeItem, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        guarded(lambda: wardrobe.wear(s, user, pet, body.item, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/unwear")
    def wardrobe_unwear(pet_id: int, body: WardrobeItem, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        guarded(lambda: wardrobe.unwear(s, user, pet, body.item, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/pong")
    def pong_invite(pet_id: int, body: PlazaTarget, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = guarded(lambda: pong.invite(s, user, pet, body.to, now_(s), pong.clock()))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/pong/{game_id}/accept")
    def pong_accept(game_id: int, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        result = guarded(lambda: pong.answer(s, user, game_id, True, now_(s), pong.clock()))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/pong/{game_id}/decline")
    def pong_decline(game_id: int, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        result = guarded(lambda: pong.answer(s, user, game_id, False, now_(s), pong.clock()))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/pong/{game_id}/move")
    def pong_move(game_id: int, body: PongMove, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        user.last_seen_at = now_(s)
        result = guarded(lambda: pong.move(s, user, game_id, body.x, now_(s), pong.clock()))
        s.commit()
        return result

    @app.post("/api/meetings/{meeting_id}/{answer}")
    def plaza_meeting_answer(meeting_id: int, answer: str, request: Request, s: Session = Depends(session)):
        if answer not in ("accept", "decline"):
            raise HTTPException(404, "no existe")
        user = me(request, s)
        result = guarded(lambda: plaza.meeting_answer(s, user, meeting_id, answer == "accept", now_(s)))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/plaza/invitations/{inv_id}/{answer}")
    def plaza_answer(inv_id: int, answer: str, request: Request, s: Session = Depends(session)):
        if answer not in ("accept", "decline"):
            raise HTTPException(404, "no existe")
        user = me(request, s)
        guarded(lambda: plaza.respond(s, user, inv_id, answer == "accept", now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/ball/start")
    def ball_start(pet_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = guarded(lambda: pets.ball_start(s, user, pet, now_(s)))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/pets/{pet_id}/ball/finish")
    def ball_finish(pet_id: int, body: BallResult, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        result = guarded(lambda: pets.ball_finish(s, user, pet, body.hits, now_(s)))
        s.commit()
        return {**result, **state(s, user)}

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

    @app.post("/api/pets/{pet_id}/clinic/{kind}")
    def clinic_service(pet_id: int, kind: str, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        guarded(lambda: pets.clinic_service(s, user, pet, kind, now_(s)))
        s.commit()
        return state(s, user)

    if os.environ.get("MASCOTAS2_DEV_TOOLS") == "1":
        dev_email = "dev@local.test"

        @app.get("/api/dev")
        def dev_info(s: Session = Depends(session)):
            return {"enabled": True, "offset_h": offset(s).total_seconds() / 3600}

        @app.post("/api/dev/login")
        def dev_login(request: Request, s: Session = Depends(session)):
            user = s.scalar(select(db.User).where(db.User.email == dev_email))
            if user is None:
                user = db.User(email=dev_email, password_hash=hash_password(secrets.token_urlsafe(16)), alias="probador", created_at=now_(s), ratos=pets.CFG["start_ratos"], last_pay_at=now_(s), is_admin=True)
                s.add(user)
                s.commit()
            user.is_admin = True
            user.is_tester = True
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
            s.execute(db.Pantry.__table__.delete().where(db.Pantry.user_id == user.id))
            for p in s.scalars(select(db.Pet).where(db.Pet.user_id == user.id)).all():
                s.execute(db.Act.__table__.delete().where(db.Act.pet_id == p.id))
                s.delete(p)
            user.ratos = pets.CFG["start_ratos"]
            user.last_pay_at = now_(s)
            s.merge(db.Kv(key="clock_offset_h", value="0"))
            s.commit()
            return state(s, user)

    @app.get("/normas")
    def rules_page(request: Request):
        lang = request.query_params.get("lang") or request.headers.get("accept-language", "es")[:2]
        return HTMLResponse(rules_html(i18n.clean(lang)))

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
