# Mascotas

**Cuidar también se juega.**

Juego de cuidar mascotas donde el dueño puede equivocarse y la mascota sufre las consecuencias.
Web: https://mimascotavirtual.com · Las reglas están en [REGLAS.md](REGLAS.md) y, dentro del juego, en `/normas` (castellano, catalán e inglés).

## Qué hay hoy

- **Cuidado diario:** comer, beber, limpiar y mover. Las necesidades se reinician cada día; el descuido provoca enfermedad, clínica, protectora y, sin xip, pérdida.
- **Clínica:** xip, vacuna por etapas, licencia (obligatoria para adoptar más mascotas) y tratamientos. Brotes de virus y epidemia con inmunidad por vacuna.
- **Ratos:** la moneda del juego. Paga semanal, banco central y descubierto limitado para lo esencial.
- **Lugares:** Clínica, Súper, Despensa, Accesorios y Protectora (Peluquería y Escuela, pronto).
- **Accesorios:** collar, jaula, sombrero y abrigo; frenan la pérdida de cariño.
- **Plaza:** amistad entre mascotas con xip de distintos jugadores, quedadas virtuales y en línea, filtro por especie, páginas de 24 (las que tienen al dueño conectado van primero) y las amigas siempre arriba.
- **Ping-pong en directo** entre amigos, en dos tiempos, con premio por tiempo ganado y revancha.
- **Avisos:** buzón 🔔 y notificaciones push (Web Push, sin Firebase). Instalable como app (PWA), también en iPhone.
- **Tres idiomas:** castellano, catalán e inglés, elegidos en el menú ☰. El texto del juego se guarda en castellano y se traduce al mostrarlo (`i18n.py` en el servidor, `static/i18n.js` en la página).
- **Cuentas:** verificación del correo, recuperar contraseña y borrar la cuenta en dos pasos (escribir el nombre de una mascota o 4 dígitos, y confirmar con un enlace enviado por correo).
- **Protectora de adopción:** al borrar la cuenta, las mascotas pasan a un usuario del sistema (`is_system`) y esperan casa. Otro jugador puede adoptarlas gratis, con las mismas reglas de adopción.
- **Vecindario:** 12 mascotas fijas en la Plaza (`residents.py`), congeladas en el tiempo, para que los jugadores nuevos siempre tengan con quién hacer amistad. Aceptan la amistad al momento, con un máximo de 2 por jugador, y no juegan al ping-pong ni quedan.
- **Buscadores:** `/robots.txt` y `/sitemap.xml` (`seo.py`), título, `canonical` y datos estructurados en la portada, `canonical` y `hreflang` en normas y privacidad, e imagen para compartir `static/og.png` (1200×630).
- **Administración:** en ☰ → 🛠️ Admin están 👥 Usuarios (lista con correos ocultos en parte), 📊 Actividad, 📈 Retención (volvieron el día 1, 3, 7 y 14 por semana de alta, cuentas aparte de invitados; `retention.py`) y ⚙️ Valores. Solo la ven las cuentas marcadas como administradoras.
- **Actividad (solo administración):** cada acción y cada movimiento de ratos se apunta (`activity.py`, tabla `activity_log`); se ve en ☰ → 🛠️ Admin → 📊 Actividad. Se guardan 90 días: lo anterior se borra solo cada 15 minutos, por lotes. Si un jugador borra su cuenta, sus datos quedan sin identificar.
- **Bienestar:** se mide el tiempo con el juego a la vista (`usage.py`, tabla `usage_day`). Al jugador se le da un aviso amable pasado un tiempo al día; la administración ve una tabla con quién se pasa varios días seguidos. Los umbrales se cambian en ⚙️ Valores.
- **Versión visible** en el menú, y aviso «Hay una versión nueva» si la página abierta ya no coincide con el servidor.

## Tecnología

Python / FastAPI, SQLAlchemy y MySQL (base `mascotas2`; tests en `mascotas2_testing`). Una sola página HTML sin framework (`static/index.html`). Las tablas y columnas nuevas se crean o se migran solas al arrancar (`db.make_engine`).

| Archivo | Qué hace |
|---|---|
| `app.py` | API y rutas, cuentas, correo, protectora |
| `db.py` | Modelos y migraciones automáticas |
| `pets.py` | Reglas de la mascota: necesidades, descuido, clínica, ajustes |
| `plaza.py`, `pong.py` | Plaza, amistades, quedadas y ping-pong |
| `shop.py`, `wardrobe.py` | Súper y despensa; accesorios |
| `notify.py`, `push.py` | Buzón y notificaciones push |
| `mailer.py` | Correos de verificación, recuperación y borrado |
| `i18n.py`, `static/i18n.js`, `rules.py` | Traducciones y página de normas |
| `residents.py` | El Vecindario (mascotas fijas de la Plaza) |
| `activity.py`, `usage.py` | Recogida de actividad y de tiempo de uso, para administración |
| `version.py` | Versión calculada con la fecha del último cambio |
| `test_api.py` | Tests (usan MySQL real) |

## Puesta en marcha en local

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.\iniciar-local.ps1
```

`iniciar-local.ps1` arranca http://127.0.0.1:8001/ con las herramientas de prueba activadas: entrar sin contraseña, adelantar el reloj y empezar de cero. La base de datos debe existir.

## Variables de entorno

Los valores nunca van en el repositorio.

| Variable | Para qué |
|---|---|
| `MASCOTAS2_DB_URL` | Conexión a MySQL |
| `MASCOTAS2_SECRET` | Secreto de las sesiones |
| `MASCOTAS2_BASE_URL` | Dirección pública, para los enlaces de los correos |
| `MASCOTAS2_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `MASCOTAS2_MAIL_FROM` | Envío de correo (por defecto, un SMTP local) |
| `MASCOTAS2_VAPID_PUBLIC`, `_PRIVATE`, `_SUB` | Claves de las notificaciones push |
| `MASCOTAS2_REQUIRE_VERIFY` | `1` (por defecto) exige verificar el correo para jugar |
| `MASCOTAS2_DEV_TOOLS` | `1` activa las herramientas de prueba; nunca en producción |

## Tests

```powershell
.venv\Scripts\python.exe -m unittest test_api
```

Hace falta MySQL con la base `mascotas2_testing`. Los tests usan el reloj fijado a mediodía de Madrid y no envían correos reales.

## Marcas de tester

Una cuenta con `is_tester = 1` ve la tarjeta 🧪 Pruebas (adelantar el reloj de todo el juego y avisar a otro jugador). Se quitan antes de abrir el juego. Para volver a probar: `UPDATE users SET is_tester = 1 WHERE email = '...'`.
