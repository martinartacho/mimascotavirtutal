from __future__ import annotations

import hashlib
import logging
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

import db
import i18n
import mailer as mailer_mod
import pets
import privacy
import activity
import notify
import chat
import live
import plaza
import daygoals
import floors
import quests
import pong
import rules
import wardrobe
import push
import ratelimit
import retention
import seo
import reminders
import guide
import referrals
import school
import residents
import shop
import usage
from version import VERSION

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
    invite: str = ""


class GuestIn(BaseModel):
    species: str
    name: str = ""


GUEST_PER_IP_DAY = 5
GUEST_NAMES = {
    "es": {"cat": "Mi gato", "dog": "Mi perro", "rabbit": "Mi conejo"},
    "ca": {"cat": "El meu gat", "dog": "El meu gos", "rabbit": "El meu conill"},
    "en": {"cat": "My cat", "dog": "My dog", "rabbit": "My rabbit"},
}


class QuestDone(BaseModel):
    place: str
    found: int


class SchoolStart(BaseModel):
    order: str


class SchoolAnswer(BaseModel):
    answer: list[int]


class RemindersIn(BaseModel):
    on: bool


class HolidayIn(BaseModel):
    days: int


class TokenBody(BaseModel):
    token: str


class AdoptFromShelter(BaseModel):
    name: str = ""


class ConfirmBody(BaseModel):
    confirm: str


class EmailBody(BaseModel):
    email: str


class ResetBody(BaseModel):
    token: str
    password: str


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


class ChatText(BaseModel):
    to: int
    body: str


class ChatBlockIn(BaseModel):
    to: int
    on: bool


class ChatReportIn(BaseModel):
    message_id: int


class WardrobeItem(BaseModel):
    item: str


class PongMove(BaseModel):
    x: float | None = None


class BallResult(BaseModel):
    hits: int


class Advance(BaseModel):
    hours: float


def create_app(engine=None, secret: str | None = None, mailer=None, require_verify: bool | None = None, seed_residents: bool | None = None) -> FastAPI:
    mailer = mailer or mailer_mod.smtp_mailer
    if require_verify is None:
        require_verify = os.environ.get("MASCOTAS2_REQUIRE_VERIFY", "1") == "1"
    base_url = os.environ.get("MASCOTAS2_BASE_URL", "https://mascotas.artacho.org").rstrip("/")
    engine = engine or db.make_engine(os.environ.get("MASCOTAS2_DB_URL", "mysql+pymysql://root@127.0.0.1:3306/mascotas2"))
    Session_ = db.make_session_factory(engine)
    push.configure(Session_)
    app = FastAPI(title="Mascotas")
    with Session_() as boot:
        pets.backfill_diary(boot)
        pets.load_settings(boot)
        import achievements
        achievements.backfill(boot, datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0))
        if seed_residents if seed_residents is not None else os.environ.get("MASCOTAS2_RESIDENTS", "1") == "1":
            residents.setup(boot, hash_password(secrets.token_urlsafe(32)), datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0))
    if os.environ.get("MASCOTAS2_REMINDERS", "1") == "1":
        def clock_hours(s: Session) -> float:
            row = s.get(db.Kv, "clock_offset_h")
            return float(row.value) if row else 0.0

        reminders.start(Session_, mailer, base_url, clock_hours)
    app.add_middleware(SessionMiddleware, secret_key=secret or os.environ.get("MASCOTAS2_SECRET") or secrets.token_hex(24), max_age=60 * 60 * 24 * 30)

    @app.middleware("http")
    async def track_activity(request: Request, call_next):
        state = activity.begin()
        response = await call_next(request)
        route = request.scope.get("route")
        if response.status_code < 400 and route is not None and activity.counts_as_action(request.method, route.path) and state["uid"] is not None:
            try:
                with Session_() as log_session:
                    log_session.add_all(activity.rows_for(state, route.path, datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)))
                    log_session.commit()
            except Exception:
                logging.getLogger("mascotas2.activity").exception("activity could not be recorded")
        return response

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

    def me(request: Request, s: Session, need_verified: bool = True) -> db.User:
        user = s.get(db.User, request.session.get("uid") or 0)
        if user is None:
            raise HTTPException(401, "entra con tu cuenta")
        if need_verified and require_verify and user.email_verified_at is None and not user.is_guest:
            raise HTTPException(403, "verifica tu correo para jugar")
        activity.who(user.id)
        if not user.is_system:
            usage.touch(s, user.id, real_now())
        lang = request.headers.get("x-lang")
        if lang in i18n.LANGS and user.lang != lang:
            user.lang = lang
        return user

    def no_guest(user: db.User) -> None:
        if user.is_guest:
            raise HTTPException(403, "Modo invitado: crea tu cuenta para usar esto.")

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

    def adoption_status(shown: list[dict], guest: bool = False) -> dict:
        alive = [p for p in shown if p["state"] != "lost"]
        if guest and alive:
            return {"allowed": False, "reason": "Con una cuenta puedes adoptar más mascotas: en modo invitado solo tienes una."}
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
        referrals.settle(s, user, now, user.email_verified_at is not None or not require_verify)
        rows = s.scalars(select(db.Pet).where(db.Pet.user_id == user.id).order_by(db.Pet.id)).all()
        shown = [pets.view(s, p, now) for p in rows]
        for p, row in zip(shown, rows):
            p["quest"] = quests.view(s, row, user, now)
            p["points"] = quests.points(s, row.id)
            p["daily"] = daygoals.view(s, row, user, p, now)
            p["pyramid"] = floors.view(s, row, p["points"], now)
        s.commit()
        outbreak = pets.current_outbreak(s, now)
        s.commit()
        living = [p["species"] for p in shown if p["state"] in ("ok", "ill")]
        return {"email": user.email, "alias": user.alias, "ratos": user.ratos, "pets": shown, "adoption": adoption_status(shown, user.is_guest),
                "pantry": shop.pantry_status(s, user.id, living),
                "pay": pets.pay_status(user, now), "admin": bool(user.is_admin), "tester": bool(user.is_tester), "clock_offset_h": round(offset(s).total_seconds() / 3600, 2) if user.is_tester else 0, "outbreak": outbreak, "plaza_pending": len(plaza.pending_received(s, user.id, now)), "meet_invites": plaza.pending_meetings(s, user.id, now), "pong_invites": pong.pending(s, user.id, now), "pong_game": pong.playing_id(s, user.id), "unread": notify.unread(s, user.id), "version": VERSION, "usage_notice": usage.notice_due(s, user.id, real_now()), "mail_reminders": bool(user.mail_reminders), "chat_muted": bool(user.chat_muted), "invite": None if user.is_guest else referrals.info(s, user), "guest": bool(user.is_guest), "guide": guide.view(s, user, now)}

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
        return {"ratos": user.ratos, "emergency_price": pets.CFG["emergency_price"], "aisles": shop.catalog(owned, user.is_guest),
                "pantry": [{"item": k, "label": shop.label(k), "icon": shop.STOCK_ICON.get(k, "📦"), "qty": v} for k, v in sorted(stock.items()) if not k.startswith(("med:", "svc:"))]}

    @app.post("/api/shop/checkout")
    def shop_checkout(body: Cart, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        if user.is_guest and any(shop.PRODUCTS.get(k, {}).get("aisle") not in shop.GUEST_AISLES for k, n in body.items.items() if n):
            raise HTTPException(403, "Modo invitado: crea tu cuenta para comprar esto.")
        out = guarded(lambda: shop.checkout(s, user, body.items))
        user.guide_bought_at = user.guide_bought_at or now_(s)
        s.commit()
        return out

    @app.post("/api/guide/{action}")
    def guide_toggle(action: str, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        if action not in ("close", "open"):
            raise HTTPException(404, "acción desconocida")
        user.guide_closed_at = now_(s) if action == "close" else None
        s.commit()
        return {"guide": guide.view(s, user, now_(s))}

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


    @app.post("/api/guest", status_code=201)
    def start_guest(body: GuestIn, request: Request, s: Session = Depends(session)):
        if body.species not in pets.SPECIES:
            raise HTTPException(422, "elige una especie")
        ip = ratelimit.client_ip(request)
        try:
            ratelimit.check(f"guest:{ip}", GUEST_PER_IP_DAY, 86400)
        except HTTPException:
            raise HTTPException(429, "demasiados invitados desde esta conexión hoy: crea una cuenta o prueba mañana")
        ratelimit.hit(f"guest:{ip}", 86400)
        lang = i18n.clean(request.headers.get("x-lang"))
        name = pets.clean_name(body.name)[:20] or GUEST_NAMES[lang if lang in ("ca", "en") else "es"][body.species]
        now = now_(s)
        token = secrets.token_hex(8)
        user = db.User(email=f"invitado-{token}@guest.invalid", password_hash=hash_password(secrets.token_urlsafe(32)), alias="Invitado", created_at=now,
                       ratos=pets.CFG["start_ratos"] + pets.CFG["pay_weekly"], last_pay_at=now, last_seen_at=now, lang=lang, is_guest=True)
        s.add(user)
        s.flush()
        pet = db.Pet(user_id=user.id, name=name, species=body.species, sex=secrets.choice(list(pets.SEX_NAME)), born_at=now - timedelta(days=pets.AGES["adulto"]),
                     state="ok", state_since=now, ladder_reset_at=now, baseline_at=now, affection=60, affection_at=now)
        s.add(pet)
        s.flush()
        pets.skip_past_outbreaks(s, pet, now)
        pets.log(s, pet, now, "adopted", f"{{Adoptado|Adoptada}}: {pets.SPECIES[pet.species]} {pets.SEX_NAME[pet.sex]}, {{adulto|adulta}}.")
        pets.log(s, pet, now, "pay", f"Primera paga por adoptar: +{pets.CFG['pay_weekly']} ratos.")
        s.commit()
        request.session["uid"] = user.id
        return {"ok": True}

    @app.post("/api/guest/upgrade")
    def upgrade_guest(body: Credentials, request: Request, tasks: BackgroundTasks, s: Session = Depends(session)):
        user = me(request, s, need_verified=False)
        if not user.is_guest:
            raise HTTPException(409, "esta cuenta ya está registrada")
        email = body.email.strip().lower()
        if "@" not in email or len(body.password) < 8 or not 3 <= len(body.alias.strip()) <= 20:
            raise HTTPException(422, "correo válido, contraseña de 8 o más y alias de 3 a 20 letras")
        inviter = referrals.inviter_for(s, body.invite)
        if body.invite.strip() and inviter is None:
            raise HTTPException(422, "ese código de amigo no existe")
        user.email, user.password_hash, user.alias = email, hash_password(body.password), body.alias.strip()
        user.is_guest, user.was_guest, user.email_verified_at, user.invited_by = False, True, None, (inviter.id if inviter else None)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "ese correo ya está registrado")
        if require_verify:
            send_token(s, user, "verify", tasks)
        else:
            user.email_verified_at = now_(s)
            s.commit()
        return {"ok": True}

    @app.post("/api/register", status_code=201)
    def register(body: Credentials, request: Request, tasks: BackgroundTasks, s: Session = Depends(session)):
        ip = ratelimit.client_ip(request)
        ratelimit.check(f"reg:{ip}", 5, 3600)
        ratelimit.hit(f"reg:{ip}", 3600)
        email = body.email.strip().lower()
        if "@" not in email or len(body.password) < 8 or not 3 <= len(body.alias.strip()) <= 20:
            raise HTTPException(422, "correo válido, contraseña de 8 o más y alias de 3 a 20 letras")
        inviter = referrals.inviter_for(s, body.invite)
        if body.invite.strip() and inviter is None:
            raise HTTPException(422, "ese código de amigo no existe")
        user = db.User(email=email, password_hash=hash_password(body.password), alias=body.alias.strip(), created_at=now_(s), ratos=pets.CFG["start_ratos"], last_pay_at=now_(s), lang=i18n.clean(request.headers.get("x-lang")), invited_by=inviter.id if inviter else None)
        s.add(user)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "ese correo ya está registrado")
        request.session["uid"] = user.id
        if require_verify:
            send_token(s, user, "verify", tasks)
        return {"ok": True}

    def real_now() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

    def send_token(s: Session, user: db.User, kind: str, tasks: BackgroundTasks) -> bool:
        now = real_now()
        last = s.scalar(select(func.max(db.AuthToken.created_at)).where(db.AuthToken.user_id == user.id, db.AuthToken.kind == kind))
        if last is not None and (now - last).total_seconds() < 60:
            return False
        recent = s.scalar(select(func.count()).select_from(db.AuthToken).where(db.AuthToken.user_id == user.id, db.AuthToken.kind == kind, db.AuthToken.created_at > now - timedelta(hours=1)))
        if recent >= 5:
            return False
        token = secrets.token_urlsafe(32)
        s.add(db.AuthToken(user_id=user.id, kind=kind, token_hash=hashlib.sha256(token.encode()).hexdigest(), created_at=now, expires_at=now + (timedelta(hours=24) if kind == "verify" else timedelta(hours=1))))
        s.commit()
        subject, body = mailer_mod.compose(kind, user.lang, f"{base_url}/#{kind}={token}")
        tasks.add_task(mailer, user.email, subject, body)
        return True

    def consume_token(s: Session, token: str, kind: str) -> db.User | None:
        row = s.scalar(select(db.AuthToken).where(db.AuthToken.token_hash == hashlib.sha256(token.encode()).hexdigest(), db.AuthToken.kind == kind))
        if row is None:
            return None
        user = s.get(db.User, row.user_id)
        expired = row.expires_at < real_now()
        s.query(db.AuthToken).filter(db.AuthToken.user_id == row.user_id, db.AuthToken.kind == kind).delete()
        s.commit()
        return None if expired else user

    @app.post("/api/verify")
    def verify_email(body: TokenBody, s: Session = Depends(session)):
        user = consume_token(s, body.token, "verify")
        if user is None:
            raise HTTPException(400, "el enlace no es válido o ha caducado")
        user.email_verified_at = user.email_verified_at or now_(s)
        s.commit()
        return {"ok": True}

    def shelter_user(s: Session, now: datetime) -> db.User:
        user = s.scalar(select(db.User).where(db.User.email == residents.SHELTER_EMAIL))
        if user is None:
            user = db.User(email=residents.SHELTER_EMAIL, password_hash=hash_password(secrets.token_urlsafe(32)), alias="Protectora", ratos=0, is_system=True, created_at=now, email_verified_at=now)
            s.add(user)
            s.flush()
        return user

    def send_to_shelter(s: Session, pet: db.Pet, shelter: db.User, now: datetime) -> None:
        for model in (db.Invitation, db.Meeting, db.PongGame):
            s.query(model).filter(or_(model.from_pet_id == pet.id, model.to_pet_id == pet.id)).delete(synchronize_session=False)
        s.query(db.Act).filter(db.Act.pet_id == pet.id).delete(synchronize_session=False)
        s.query(db.Event).filter(db.Event.pet_id == pet.id).delete(synchronize_session=False)
        pet.user_id = shelter.id
        pet.state, pet.illness, pet.state_since, pet.baseline_at, pet.ladder_reset_at = "ok", None, now, now, now
        pet.affection, pet.affection_at, pet.accessories, pet.licensed_at, pet.outbreak_seen, pet.frozen = 100, now, None, None, 0, True
        pet.pause_until = pet.pause_ended_at = pet.groomed_at = pet.schooled_at = pet.diploma_at = None
        pets.log(s, pet, now, "shelter_in", "Llegó a la protectora: su cuidador se fue del juego.")

    def remove_account(s: Session, user: db.User) -> None:
        now = now_(s)
        mine = s.scalars(select(db.Pet).where(db.Pet.user_id == user.id)).all()
        if any(p.state != "lost" for p in mine):
            shelter = shelter_user(s, now)
            for pet in mine:
                if pet.state != "lost":
                    send_to_shelter(s, pet, shelter, now)
        s.flush()
        s.expire_all()
        s.delete(s.get(db.User, user.id))
        s.commit()

    @app.post("/api/account/delete")
    def delete_account(body: ConfirmBody, request: Request, tasks: BackgroundTasks, s: Session = Depends(session)):
        user = me(request, s, need_verified=False)
        if user.is_admin or user.is_system:
            raise HTTPException(403, "la cuenta de administración no se puede borrar")
        names = [n.strip().casefold() for n in s.scalars(select(db.Pet.name).where(db.Pet.user_id == user.id, db.Pet.state != "lost")).all()]
        typed = body.confirm.strip()
        if (names and typed.casefold() not in names) or (not names and not (len(typed) == 4 and typed.isdigit())):
            raise HTTPException(422, "lo que has escrito no coincide")
        if not send_token(s, user, "delete", tasks):
            raise HTTPException(429, "espera un minuto antes de pedir otro correo")
        return {"ok": True}

    @app.post("/api/account/delete/confirm")
    def delete_account_confirm(body: TokenBody, request: Request, s: Session = Depends(session)):
        user = consume_token(s, body.token, "delete")
        if user is None or user.is_admin or user.is_system:
            raise HTTPException(400, "el enlace no es válido o ha caducado")
        remove_account(s, user)
        request.session.clear()
        return {"ok": True}

    @app.post("/api/usage/ack")
    def usage_ack(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        usage.ack(s, user.id, real_now())
        s.commit()
        return {"ok": True}

    @app.get("/api/admin/retention")
    def admin_retention(request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        return retention.report(s, real_now())

    @app.get("/api/admin/users")
    def admin_users(request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        counts = dict(s.execute(select(db.Pet.user_id, func.count()).group_by(db.Pet.user_id)).all())

        def mask(email: str) -> str:
            name, _, domain = email.partition("@")
            return f"{name[:2]}***@{domain}"

        rows = []
        for u in s.scalars(select(db.User).where(db.User.is_system == False).order_by(db.User.created_at.desc())).all():  # noqa: E712
            rows.append({"id": u.id, "alias": u.alias, "email": "(invitado)" if u.is_guest else mask(u.email), "created": u.created_at.isoformat(sep=" ")[:16],
                         "seen": u.last_seen_at.isoformat(sep=" ")[:16] if u.last_seen_at else "", "guest": bool(u.is_guest), "verified": bool(u.email_verified_at),
                         "admin": bool(u.is_admin), "pets": counts.get(u.id, 0), "ratos": u.ratos})
        return {"users": rows, "total": len(rows), "guests": sum(r["guest"] for r in rows)}

    @app.get("/api/admin/usage")
    def admin_usage(request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        return {"users": usage.report(s, real_now()), "alert_min": pets.CFG["usage_alert_min"], "alert_days": pets.CFG["usage_alert_days"]}

    @app.get("/api/admin/activity")
    def admin_activity(request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        aliases = {u.id: u.alias for u in s.scalars(select(db.User)).all()}
        users: dict = {}
        daily: dict = {}
        kinds: dict = {}
        for r in s.scalars(select(db.ActivityLog).order_by(db.ActivityLog.at)).all():
            day = r.at.replace(tzinfo=timezone.utc).astimezone(pets.GAME_TZ).date()
            u = users.setdefault(r.user_id, {"alias": aliases.get(r.user_id, "(cuentas borradas)"), "days": set(), "actions": 0, "excess": 0, "ratos_in": 0, "ratos_out": 0, "last": None})
            u["ratos_in"] += r.ratos_in
            u["ratos_out"] += r.ratos_out
            d = daily.setdefault(day, {"day": day.isoformat(), "actions": 0, "ratos_in": 0, "ratos_out": 0, "users": set()})
            d["ratos_in"] += r.ratos_in
            d["ratos_out"] += r.ratos_out
            if r.is_action:
                u["actions"] += 1
                u["days"].add(day)
                u["last"] = r.at.isoformat(sep=" ")
                u["excess"] += r.tag == "excess"
                d["actions"] += 1
                d["users"].add(r.user_id)
                kinds[r.kind] = kinds.get(r.kind, 0) + 1
        per_user = [{**{k: v for k, v in u.items() if k != "days"}, "active_days": len(u["days"])} for u in users.values()]
        per_user.sort(key=lambda u: -u["actions"])
        per_day = [{**{k: v for k, v in d.items() if k != "users"}, "players": len(d["users"])} for d in sorted(daily.values(), key=lambda d: d["day"], reverse=True)[:30]]
        return {"users": per_user, "days": per_day, "kinds": sorted(kinds.items(), key=lambda kv: -kv[1]),
                "totals": {"actions": sum(u["actions"] for u in per_user), "ratos_in": sum(u["ratos_in"] for u in per_user), "ratos_out": sum(u["ratos_out"] for u in per_user)}}

    @app.get("/api/shelter")
    def shelter_list(request: Request, s: Session = Depends(session)):
        me(request, s)
        now = now_(s)
        shelter = s.scalar(select(db.User).where(db.User.email == residents.SHELTER_EMAIL))
        rows = s.scalars(select(db.Pet).where(db.Pet.user_id == shelter.id).order_by(db.Pet.id)).all() if shelter else []
        return {"pets": [{"id": p.id, "name": p.name, "species": p.species, "sex": p.sex, "stage": pets.stage_of((now - p.born_at).days), "age_days": (now - p.born_at).days, "chip": bool(p.chip_at)} for p in rows]}

    @app.post("/api/shelter/{pet_id}/adopt")
    def shelter_adopt(pet_id: int, body: AdoptFromShelter, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        pet = s.get(db.Pet, pet_id)
        shelter = s.scalar(select(db.User).where(db.User.email == residents.SHELTER_EMAIL))
        if pet is None or shelter is None or pet.user_id != shelter.id:
            raise HTTPException(404, "esa mascota ya no está en la protectora")
        name = pets.clean_name(body.name) or pet.name
        if not 1 <= len(name) <= 20:
            raise HTTPException(422, "elige un nombre de 1 a 20 letras")
        current = state(s, user)["adoption"]
        if not current["allowed"]:
            raise HTTPException(409, current["reason"])
        now = now_(s)
        first = not s.scalar(select(func.count()).select_from(db.Pet).where(db.Pet.user_id == user.id))
        pet.user_id, pet.name = user.id, name
        pet.state, pet.illness, pet.state_since, pet.baseline_at, pet.ladder_reset_at, pet.frozen = "ok", None, now, now, now, False
        pets.skip_past_outbreaks(s, pet, now)
        pets.log(s, pet, now, "adopted", "{Adoptado|Adoptada} de la protectora.")
        welcome = 0
        if first:
            welcome = pets.CFG["pay_weekly"]
            user.ratos += welcome
            user.last_pay_at = now
            pets.log(s, pet, now, "pay", f"Primera paga por adoptar: +{welcome} ratos.")
        s.commit()
        return {**state(s, user), "welcome_pay": welcome}

    @app.post("/api/resend-verification")
    def resend_verification(request: Request, tasks: BackgroundTasks, s: Session = Depends(session)):
        user = me(request, s, need_verified=False)
        if user.email_verified_at is not None:
            return {"ok": True, "sent": False}
        if not send_token(s, user, "verify", tasks):
            raise HTTPException(429, "espera un minuto antes de pedir otro correo")
        return {"ok": True, "sent": True}

    @app.post("/api/forgot")
    def forgot_password(body: EmailBody, request: Request, tasks: BackgroundTasks, s: Session = Depends(session)):
        user = s.scalar(select(db.User).where(db.User.email == body.email.strip().lower()))
        if user is not None:
            if request.headers.get("x-lang") in i18n.LANGS:
                user.lang = request.headers["x-lang"]
            send_token(s, user, "reset", tasks)
        return {"ok": True}

    @app.post("/api/reset")
    def reset_password(body: ResetBody, request: Request, s: Session = Depends(session)):
        if len(body.password) < 8:
            raise HTTPException(422, "la contraseña necesita 8 o más caracteres")
        user = consume_token(s, body.token, "reset")
        if user is None:
            raise HTTPException(400, "el enlace no es válido o ha caducado")
        user.password_hash = hash_password(body.password)
        user.email_verified_at = user.email_verified_at or now_(s)
        s.commit()
        request.session.clear()
        return {"ok": True}

    @app.post("/api/login")
    def login(body: Credentials, request: Request, s: Session = Depends(session)):
        ip = ratelimit.client_ip(request)
        email = body.email.strip().lower()
        ratelimit.check(f"login:{ip}", 30, 900)
        ratelimit.check(f"login:{ip}:{email}", 8, 900)
        user = s.scalar(select(db.User).where(db.User.email == email))
        if user is None or not check_password(body.password, user.password_hash):
            ratelimit.hit(f"login:{ip}", 900)
            ratelimit.hit(f"login:{ip}:{email}", 900)
            raise HTTPException(401, "correo o contraseña incorrectos")
        ratelimit.reset(f"login:{ip}:{email}")
        request.session["uid"] = user.id
        return {"ok": True, "lang": user.lang}

    @app.post("/api/logout")
    def logout(request: Request):
        request.session.clear()
        return {"ok": True}

    @app.get("/api/state")
    def get_state(request: Request, s: Session = Depends(session)):
        user = me(request, s, need_verified=False)
        if require_verify and user.email_verified_at is None and not user.is_guest:
            return {"unverified": True, "email": user.email, "alias": user.alias, "version": VERSION}
        if user.is_guest:
            request.session["seen"] = int(real_now().timestamp() // 86400)
        return state(s, user)

    @app.post("/api/pets", status_code=201)
    def adopt(body: NewPet, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        name = pets.clean_name(body.name)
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
        pets.skip_past_outbreaks(s, pet, now)
        pets.log(s, pet, now, "adopted", f"{{Adoptado|Adoptada}}: {pets.SPECIES[body.species]} {pets.SEX_NAME[body.sex]}, {pets.age_label(body.age)}.")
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
        no_guest(user)
        try:
            page = int(request.query_params.get("page", "1"))
        except ValueError:
            page = 1
        data = guarded(lambda: plaza.plaza(s, user, pet, now_(s), request.query_params.get("species", "all"), page))
        s.commit()
        return data

    @app.post("/api/pets/{pet_id}/plaza/invite")
    def plaza_invite(pet_id: int, body: PlazaTarget, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        result = guarded(lambda: plaza.invite(s, user, pet, body.to, now_(s)))
        s.commit()
        return {"result": result, **state(s, user)}

    @app.post("/api/pets/{pet_id}/plaza/unfriend")
    def plaza_unfriend(pet_id: int, body: PlazaTarget, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: plaza.unfriend(s, user, pet, body.to, now_(s)))
        s.commit()
        return state(s, user)

    @app.get("/api/pets/{pet_id}/chat/{friend_id}")
    def chat_thread(pet_id: int, friend_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        friend = s.get(db.Pet, friend_id)
        if friend is None:
            raise HTTPException(404, "mascota no encontrada")
        data = guarded(lambda: chat.thread(s, pet, friend, now_(s)))
        s.commit()
        return data

    @app.websocket("/ws/chat")
    async def chat_socket(ws: WebSocket):
        origin = ws.headers.get("origin")
        if origin and urlparse(origin).netloc != ws.headers.get("host"):
            await ws.close(code=1008)
            return
        uid = ws.session.get("uid") or 0
        if not uid:
            await ws.close(code=1008)
            return
        await ws.accept()
        live.hub.add(uid, ws)
        try:
            while True:
                if await ws.receive_text() == "ping":
                    await ws.send_text("pong")
        except WebSocketDisconnect:
            pass
        finally:
            live.hub.remove(uid, ws)

    @app.post("/api/pets/{pet_id}/chat/text")
    def chat_text(pet_id: int, body: ChatText, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        try:
            target = chat.send_text(s, user, pet, body.to, body.body, now_(s))
        except pets.GameError as e:
            s.commit()
            raise HTTPException(e.status, str(e))
        s.commit()
        live.hub.push(target.user_id, {"type": "msg", "from_pet": pet.id, "to_pet": target.id})
        return {"ok": True}

    @app.post("/api/chat/report")
    def chat_report(body: ChatReportIn, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        no_guest(user)
        guarded(lambda: chat.report(s, user, body.message_id, now_(s)))
        s.commit()
        return {"ok": True}

    @app.post("/api/pets/{pet_id}/chat/{friend_id}/clear")
    def chat_clear(pet_id: int, friend_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: chat.clear(s, user, pet, friend_id, now_(s)))
        s.commit()
        return {"ok": True}

    @app.post("/api/pets/{pet_id}/chat/block")
    def chat_block(pet_id: int, body: ChatBlockIn, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        result = guarded(lambda: chat.block(s, user, pet, body.to, body.on, now_(s)))
        s.commit()
        return {"blocked": result}

    @app.post("/api/account/chat-mute")
    def chat_mute(body: RemindersIn, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        no_guest(user)
        user.chat_muted = body.on
        s.commit()
        return state(s, user)

    @app.get("/api/admin/chat-reports")
    def admin_chat_reports(request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        return {"reports": chat.reports_for_admin(s, now_(s))}

    @app.post("/api/admin/chat-reports/{pet_id}/lift")
    def admin_chat_lift(pet_id: int, request: Request, s: Session = Depends(session)):
        admin_user(request, s)
        chat.lift_ban(s, pet_id)
        s.commit()
        return {"ok": True}

    @app.post("/api/chat/read")
    def chat_read(request: Request, s: Session = Depends(session)):
        user = me(request, s)
        no_guest(user)
        chat.mark_read(s, user.id, now_(s))
        s.commit()
        return {"ok": True}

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
        body = {"name": "Mascotas", "short_name": "Mascotas", "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#f4f1ea", "theme_color": "#2e7d5b", "lang": "es", "icons": icons}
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
        no_guest(user)
        result = guarded(lambda: plaza.meet(s, user, pet, body.to, kind, now_(s)))
        s.commit()
        return {**result, **state(s, user)}

    @app.get("/api/pets/{pet_id}/wardrobe")
    def wardrobe_list(pet_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        result = wardrobe.listing(s, user, pet, now_(s))
        s.commit()
        return result

    @app.post("/api/pets/{pet_id}/wear")
    def wardrobe_wear(pet_id: int, body: WardrobeItem, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: wardrobe.wear(s, user, pet, body.item, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/unwear")
    def wardrobe_unwear(pet_id: int, body: WardrobeItem, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: wardrobe.unwear(s, user, pet, body.item, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/pong")
    def pong_invite(pet_id: int, body: PlazaTarget, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        result = guarded(lambda: pong.invite(s, user, pet, body.to, now_(s), pong.clock()))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/pong/{game_id}/accept")
    def pong_accept(game_id: int, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        no_guest(user)
        result = guarded(lambda: pong.answer(s, user, game_id, True, now_(s), pong.clock()))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/pong/{game_id}/decline")
    def pong_decline(game_id: int, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        no_guest(user)
        result = guarded(lambda: pong.answer(s, user, game_id, False, now_(s), pong.clock()))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/pong/{game_id}/move")
    def pong_move(game_id: int, body: PongMove, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        no_guest(user)
        user.last_seen_at = now_(s)
        result = guarded(lambda: pong.move(s, user, game_id, body.x, now_(s), pong.clock()))
        s.commit()
        return result

    @app.post("/api/meetings/{meeting_id}/{answer}")
    def plaza_meeting_answer(meeting_id: int, answer: str, request: Request, s: Session = Depends(session)):
        if answer not in ("accept", "decline"):
            raise HTTPException(404, "no existe")
        user = me(request, s)
        no_guest(user)
        result = guarded(lambda: plaza.meeting_answer(s, user, meeting_id, answer == "accept", now_(s)))
        s.commit()
        return {**result, **state(s, user)}

    @app.post("/api/plaza/invitations/{inv_id}/{answer}")
    def plaza_answer(inv_id: int, answer: str, request: Request, s: Session = Depends(session)):
        if answer not in ("accept", "decline"):
            raise HTTPException(404, "no existe")
        user = me(request, s)
        no_guest(user)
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
        if result.get("excess"):
            activity.tag("excess")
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
        no_guest(user)
        guarded(lambda: pets.clinic_service(s, user, pet, kind, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/quest/complete")
    def quest_complete(pet_id: int, body: QuestDone, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: quests.complete(s, user, pet, body.place, body.found, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/groom")
    def groom_pet(pet_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: pets.groom(s, user, pet, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/school/start")
    def school_start(pet_id: int, body: SchoolStart, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        game = guarded(lambda: school.start(s, user, pet, body.order, now_(s)))
        s.commit()
        return {"game": game, "state": state(s, user)}

    @app.post("/api/pets/{pet_id}/school/finish")
    def school_finish(pet_id: int, body: SchoolAnswer, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        result = guarded(lambda: school.finish(s, user, pet, body.answer, now_(s)))
        s.commit()
        return {"result": result, "state": state(s, user)}

    @app.post("/api/account/reminders")
    def set_reminders(body: RemindersIn, request: Request, s: Session = Depends(session)):
        user = me(request, s)
        no_guest(user)
        user.mail_reminders = body.on
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/holiday")
    def holiday_start(pet_id: int, body: HolidayIn, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: pets.start_holiday(s, user, pet, body.days, now_(s)))
        s.commit()
        return state(s, user)

    @app.post("/api/pets/{pet_id}/holiday/stop")
    def holiday_stop(pet_id: int, request: Request, s: Session = Depends(session)):
        user, pet = pet_of(request, s, pet_id)
        no_guest(user)
        guarded(lambda: pets.stop_holiday(s, user, pet, now_(s)))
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
        lang = i18n.clean(lang)
        return HTMLResponse(seo.inject(rules_html(lang), base_url, "rules", lang))

    @app.get("/privacidad")
    @app.get("/privacitat")
    @app.get("/privacy")
    def privacy_page(request: Request):
        lang = request.query_params.get("lang") or request.headers.get("accept-language", "es")[:2]
        lang = i18n.clean(lang)
        return HTMLResponse(seo.inject(privacy.render(lang), base_url, "privacy", lang))

    @app.get("/robots.txt")
    def robots_txt():
        return Response(seo.robots(base_url), media_type="text/plain")

    @app.get("/sitemap.xml")
    def sitemap_xml():
        return Response(seo.sitemap(base_url), media_type="application/xml")

    @app.get("/")
    def index(request: Request):
        page = (STATIC / "index.html").read_text(encoding="utf-8").replace("__BUILD__", VERSION).replace("__BASE__", base_url)
        page = seo.localize_home(page, seo.lang_from_query(request.query_params))
        return HTMLResponse(page, headers={"Cache-Control": "no-store"})

    @app.get("/api/version")
    def get_version():
        return {"version": VERSION}

    @app.middleware("http")
    async def revalidate_static(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/static/") and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
