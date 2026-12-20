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


def rules_html() -> str:
    h = lambda td: int(td.total_seconds() // 3600)  # noqa: E731
    p = pets
    targets = "".join(f"<li><b>{p.SPECIES[k].capitalize()}</b>: " + ", ".join(f"{n} {v}" for n, v in t.items()) + "</li>" for k, t in p.TARGETS.items())
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Normas · Mascotas 2</title><style>body{{font-family:system-ui,sans-serif;background:#f4f1ea;color:#1f2a24;margin:0;padding:12px}}
main{{max-width:560px;margin:0 auto;background:#fff;border-radius:14px;padding:16px}}h1{{font-size:1.3rem}}h2{{font-size:1.05rem;margin-top:18px}}a{{color:#2e7d5b}}</style></head><body><main>
<a href="/">← Volver al juego</a><h1>📜 Normas del juego</h1>
<p>El dueño puede equivocarse, pasarse o descuidar, y la mascota sufre las consecuencias. No hay avisos que te protejan: solo el color de los puntos te informa.</p>
<h2>Adoptar</h2><ul><li>Eliges especie, sexo, edad y nombre. Una cría tarda {p.ADULT_DAYS} días en ser adulta.</li>
<li>Mientras tengas una mascota que no sea adulta, no puedes adoptar otra. Máximo 3 mascotas.</li><li>Para adoptar otra, tus mascotas deben tener la licencia.</li></ul>
<h2>Necesidades (cada día)</h2><ul>{targets}</ul><p>El día cambia a las <b>00:00 (hora de Madrid)</b>, sin importar a qué hora hayas atendido a tu mascota ayer. Entre un cuidado y el siguiente, la mascota necesita una pausa de {p.CFG["action_pause_seconds"]} segundos (comiendo, bebiendo, limpiando…). Comer, beber y limpiar gastan una ración de tu <b>despensa</b>, también cuando te pasas.</p>
<h2>🛒 Súper y despensa</h2><ul><li>Se compra en el Súper con un carrito: eliges, pagas y lo comprado pasa a la despensa. Eliges cuántas raciones llevas (para 1, 2… 7 días o más) y pagas por ración: pienso {p.CFG["price_food"]} ratos, higiene {p.CFG["price_clean"]}, agua {p.CFG["price_water"]}.</li>
<li>El agua es gratis, pero hay que ir a cargarla.</li><li>Si te quedas sin comida o limpieza, hay una <b>ración de emergencia</b> por {p.CFG["emergency_price"]} ratos.</li>
<li>⚠️ El súper también vende cosas para personas (🧑) y limpieza del hogar (🏠). No son aptas para animales: si se las das, la mascota enferma (intoxicación).</li><li>También hay accesorios (collar, jaula, sombrero, abrigo): se compran aquí y se ponen en 🏘️ Lugares → 🎀 Accesorios.</li></ul>
<p>🏃 Por el tiempo dedicado a pasear a tu mascota ganas <b>{p.CFG["reward_move"]} rato</b>, como máximo una vez al día por mascota. Si te pasas paseando, se te restan <b>{p.CFG["penalty_move"]}</b>.</p>
<h2>Si te pasas</h2><p>Pulsar una necesidad ya cubierta es un exceso. Se cuentan los excesos de hoy:</p>
<ol><li>«¡Ya estoy llena!», sin consecuencias.</li><li>Enferma (empacho, irritación o sobreesfuerzo). El tratamiento cuesta {p.CFG["treat_cost"]} ratos.</li><li>Va a la clínica.</li></ol>
<h2>Si descuidas</h2><ul><li>Más de {h(p.LATE)} horas sin atender una necesidad: punto naranja. Más de {h(p.VERY_LATE)}: rojo.</li>
<li>{h(p.NEGLECT_ILL)} horas: enferma por descuido (el tratamiento le da un nuevo comienzo).</li><li>{h(p.NEGLECT_CLINIC)} horas: va a la clínica.</li></ul>
<h2>💗 Cariño</h2><ul><li>Cada mascota tiene un cariño de 0 a 100. Baja unos {p.CFG["affection_decay"]} puntos al día ({p.CFG["affection_decay_company"]} si vive con otra mascota que le hace compañía).</li>
<li>🤗 Las <b>caricias</b> son gratis y dan {p.CFG["affection_pet"]} puntos. 🎾 El <b>juego de la pelota</b> se juega con una pelota del Súper (pasillo 🧸 Juguetes) que da {p.CFG["ball_games"]} partidas: lanzas {p.BALL["throws"]} veces y, por cada una que la mascota recoge, ganas {p.CFG["affection_catch"]} puntos.</li>
<li>Si ya está al máximo, se queja («¡Ya estoy llena de mimos!») y no pasa nada más.</li>
<li>Con cariño a cero está <b>triste</b>: no da el rato del paseo.</li></ul>
<h2>🏛️ Plaza y amistades</h2><ul><li>En la Plaza (menú ☰) aparecen las mascotas de otros jugadores que tienen <b>xip</b>, con el alias de su dueño. Sin xip, una mascota no hace vida social.</li>
<li>La amistad es entre mascotas: pides amistad a una y su dueño acepta o rechaza. Las peticiones caducan a los {int(plaza.INVITATION_TTL.total_seconds() // 3600)} horas.</li></ul>
<h2>☕ Quedadas entre amigas</h2><ul><li>Las mascotas amigas pueden quedar si las dos tienen xip y la vacuna de su etapa y no están enfermas ni en la clínica. Cada mascota, una quedada de cada tipo al día.</li>
<li><b>Virtual</b>, cuando quieras: cada mascota gana {p.CFG["meet_virtual_affection"]} de cariño y quien la propone, {p.CFG["meet_virtual_ratos"]} rato.</li>
<li><b>En línea</b>, si el dueño de la amiga está jugando ahora: le llega la invitación y tiene 5 minutos para aceptar. Cada mascota gana {p.CFG["meet_online_affection"]} de cariño y cada jugador, {p.CFG["meet_online_ratos"]} ratos.</li></ul>
<h2>Accesorios</h2><ul>
<li>Cada mascota puede llevar hasta 2 accesorios a la vez, y solo los de su especie: collar (gatos y perros), jaula (conejos), abrigo (perros) y sombrero (todas).</li>
<li>Con un accesorio puesto, el cariño baja más despacio: {p.CFG["acc_decay_own"]} puntos menos al día con collar, jaula o abrigo, y {p.CFG["acc_decay_hat"]} con el sombrero.</li>
<li>Se ven junto a su nombre, también en la Plaza. Al quitarlo vuelve a tu despensa.</li></ul>
<h2>Ping-pong</h2><ul>
<li>Entre dos mascotas amigas, con los dos dueños en línea. Uno invita y el otro tiene 5 minutos para aceptar.</li>
<li>Se juega en dos tiempos de {p.CFG["pong_points"]} puntos: en el primero saca una mascota y en el segundo, la otra. Gana la partida quien gana más tiempos; si cada uno gana uno, es empate.</li>
<li>Las primeras {p.CFG["pong_free_games"]} partidas del día de cada pareja (los empates no cuentan): cada mascota gana {p.CFG["pong_affection"]} de cariño y cada jugador, {p.CFG["pong_ratos"]} ratos. Quien gana la partida, {p.CFG["pong_win_affection"]} de cariño y {p.CFG["pong_win_ratos"]} ratos más.</li>
<li>Se puede seguir jugando todo lo que se quiera, y el que pierde puede pedir la revancha, pero a partir de ahí solo se premia cada tiempo ganado: {p.CFG["pong_round_affection"]} de cariño y {p.CFG["pong_round_ratos"]} ratos.</li>
<li>Si alguien deja la partida más de 10 segundos, pierde y quien se queda cobra el premio base.</li></ul>
<h2>🏥 Xip, vacuna y licencia (botón «Clínica» de cada mascota)</h2><ul>
<li>Se compran en el <b>Súper, pasillo 💊 Farmacia</b>, y se aplican desde el botón «Clínica» de la mascota.</li>
<li><b>Xip</b> ({p.CFG["price_chip"]} ratos, una vez en la vida): con xip, la mascota nunca se pierde del todo en la protectora; sin xip, se pierde a los {p.SHELTER_TO_LOST.days} días.</li>
<li><b>Vacuna</b> ({p.CFG["price_vaccine"]} ratos): vale para la etapa de vida actual (cría, joven, adulto). Al cambiar de etapa hay que vacunar otra vez.</li>
<li><b>Licencia</b> ({p.CFG["price_license"]} ratos, una vez en la vida): exige xip y vacuna en vigor. Sin licencia en tus mascotas, no puedes adoptar más.</li></ul>
<h2>🦠 Virus y epidemias</h2><p>Cada {p.CFG["outbreak_min_days"]} a {p.CFG["outbreak_max_days"]} días llega un brote al juego. Un <b>virus</b> contagia a la mitad de las mascotas sin vacuna; una <b>epidemia</b>, a todas. Las vacunadas son inmunes. Una mascota enferma de virus o epidemia que pasa {h(p.OUTBREAK_ILL_TO_CLINIC)} horas sin tratamiento ingresa en la clínica.</p>
<h2>Clínica</h2><p>No sale sola: hay que pagar <b>{p.CFG["clinic_base"]} ratos + {p.CFG["clinic_per_day"]} por cada día entero</b> dentro. A los {p.CLINIC_TO_SHELTER.days} días pasa a la protectora.</p>
<h2>Protectora</h2><p>Se recupera pagando <b>{p.CFG["shelter_base"]} ratos + {p.CFG["shelter_per_day"]} por cada día entero</b>. A los {p.SHELTER_TO_LOST.days} días se pierde para siempre.</p>
<h2>Ratos</h2><p>Empiezas con {p.CFG["start_ratos"]}. Al adoptar tu primera mascota cobras una paga de {p.CFG["pay_weekly"]} ratos, y después otra cada 7 días. Puedes llegar a −{p.CFG["overdraft"]} ratos para lo esencial (tratamiento, clínica, protectora).</p>
</main></body></html>"""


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
    def rules_page():
        return HTMLResponse(rules_html())

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
