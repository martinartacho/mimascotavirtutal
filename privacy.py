"""Privacy and cookies page in Spanish, Catalan and English."""
from __future__ import annotations

import rules

CONTACT = "hartachoorg@gmail.com"

TEXT = {
    "es": {
        "title": "Privacidad y cookies · Mascotas", "back": "← Volver al juego", "h1": "🔒 Privacidad y cookies",
        "body": """<p>Mascotas es un juego gratuito. Aquí te contamos, con palabras sencillas, qué datos usa y para qué. Responsable: <b>H. Artacho</b> · contacto: <a href="mailto:{contact}">{contact}</a></p>
<h2>Qué datos guardamos</h2><ul>
<li><b>Tu cuenta:</b> correo, alias y contraseña (guardada cifrada: nadie puede verla). Si juegas como invitado, no guardamos correo.</li>
<li><b>Tu juego:</b> tus mascotas, ratos, compras, diario, amistades y mensajes del buzón 🔔.</li>
<li><b>Mensajes entre amigas:</b> los textos cortos que se envían entre mascotas amigas. Solo los ve quien los recibe (y la administración si alguien los denuncia) y se borran solas a los 30 días.</li>
<li><b>Idioma</b> y ajustes del juego.</li>
<li><b>Tiempo de uso diario,</b> solo para avisarte con cariño si llevas mucho rato jugando. Solo lo ve la administración.</li>
<li><b>Avisos en el dispositivo:</b> si los activas, guardamos el permiso que te da el navegador para enviártelos.</li>
<li>Como cualquier servidor web, los registros técnicos pueden guardar tu dirección IP durante un tiempo limitado. La usamos también, solo en memoria, para limitar abusos.</li></ul>
<h2>Para qué los usamos</h2><p>Solo para que puedas jugar: entrar en tu cuenta, cuidar a tus mascotas, conocer a otros jugadores y enviarte los correos del juego (confirmar tu cuenta, recuperar la contraseña y avisarte si tu mascota necesita atención). No hacemos publicidad ni análisis de comportamiento, y no vendemos ni cedemos tus datos.</p>
<h2>Con quién se comparten</h2><p>Con nadie, salvo el servicio que envía los correos del juego. Otros jugadores solo ven tu alias y los datos públicos de tu mascota en la Plaza.</p>
<h2>Cookies</h2><p>Usamos <b>una sola cookie técnica</b>: la de sesión, que mantiene tu cuenta abierta (hasta 30 días). Además, tu navegador guarda preferencias del juego (idioma, sonido, secciones plegadas o un código de amigo). Es todo imprescindible para jugar y no sirve para seguirte, así que no hace falta pedirte permiso.</p>
<h2>Cuánto tiempo</h2><ul><li>Mientras tengas la cuenta. Puedes borrarla cuando quieras desde ☰ → «Borrar mi cuenta».</li>
<li>Las cuentas de invitado que no se abren durante 14 días se borran solas, con su mascota.</li>
<li>Al borrar la cuenta se eliminan tus datos. Los recuentos de actividad que quedan no están unidos a ti.</li></ul>
<h2>Tus derechos</h2><p>Puedes pedir saber qué datos tenemos de ti, corregirlos o que los borremos. Borrar la cuenta lo haces tú en el juego; para lo demás, escribe a <a href="mailto:{contact}">{contact}</a>. Si crees que no hemos respondido bien, puedes reclamar ante la Agencia Española de Protección de Datos (aepd.es).</p>
<h2>Menores</h2><p>El juego es para todos. Si tienes menos de 14 años, pide permiso a tu madre, padre o tutor antes de crear una cuenta con tu correo. Como invitado no hace falta correo.</p>
<h2>Cambios</h2><p>Si cambiamos algo importante, lo avisaremos en el juego.</p>""",
    },
    "ca": {
        "title": "Privacitat i galetes · Mascotes", "back": "← Tornar al joc", "h1": "🔒 Privacitat i galetes",
        "body": """<p>Mascotes és un joc gratuït. Aquí t'expliquem, amb paraules senzilles, quines dades fa servir i per a què. Responsable: <b>H. Artacho</b> · contacte: <a href="mailto:{contact}">{contact}</a></p>
<h2>Quines dades guardem</h2><ul>
<li><b>El teu compte:</b> correu, àlies i contrasenya (guardada xifrada: ningú no la pot veure). Si jugues com a convidat, no guardem correu.</li>
<li><b>El teu joc:</b> les teves mascotes, estones, compres, diari, amistats i missatges de la bústia 🔔.</li>
<li><b>Missatges entre amigues:</b> els textos curts que s'envien entre mascotes amigues. Només els veu qui els rep (i l'administració si algú els denuncia) i s'esborren soles als 30 dies.</li>
<li><b>Idioma</b> i ajustos del joc.</li>
<li><b>Temps d'ús diari,</b> només per avisar-te amb afecte si portes molta estona jugant. Només ho veu l'administració.</li>
<li><b>Avisos al dispositiu:</b> si els actives, guardem el permís que et dona el navegador per enviar-te'ls.</li>
<li>Com qualsevol servidor web, els registres tècnics poden guardar la teva adreça IP durant un temps limitat. També la fem servir, només a la memòria, per limitar abusos.</li></ul>
<h2>Per a què les fem servir</h2><p>Només perquè puguis jugar: entrar al teu compte, cuidar les teves mascotes, conèixer altres jugadors i enviar-te els correus del joc (confirmar el compte, recuperar la contrasenya i avisar-te si la teva mascota necessita atenció). No fem publicitat ni anàlisi de comportament, i no venem ni cedim les teves dades.</p>
<h2>Amb qui es comparteixen</h2><p>Amb ningú, tret del servei que envia els correus del joc. Els altres jugadors només veuen el teu àlies i les dades públiques de la teva mascota a la Plaça.</p>
<h2>Galetes</h2><p>Fem servir <b>una sola galeta tècnica</b>: la de sessió, que manté el teu compte obert (fins a 30 dies). A més, el teu navegador guarda preferències del joc (idioma, so, seccions plegades o un codi d'amic). Tot és imprescindible per jugar i no serveix per seguir-te, així que no cal demanar-te permís.</p>
<h2>Quant de temps</h2><ul><li>Mentre tinguis el compte. Pots esborrar-lo quan vulguis des de ☰ → «Esborrar el meu compte».</li>
<li>Els comptes de convidat que no s'obren durant 14 dies s'esborren sols, amb la seva mascota.</li>
<li>En esborrar el compte s'eliminen les teves dades. Els recomptes d'activitat que queden no estan units a tu.</li></ul>
<h2>Els teus drets</h2><p>Pots demanar saber quines dades tenim teves, corregir-les o que les esborrem. Esborrar el compte ho fas tu al joc; per a la resta, escriu a <a href="mailto:{contact}">{contact}</a>. Si creus que no hem respost bé, pots reclamar davant l'Agència Espanyola de Protecció de Dades (aepd.es).</p>
<h2>Menors</h2><p>El joc és per a tothom. Si tens menys de 14 anys, demana permís a la teva mare, pare o tutor abans de crear un compte amb el teu correu. Com a convidat no cal correu.</p>
<h2>Canvis</h2><p>Si canviem alguna cosa important, ho avisarem al joc.</p>""",
    },
    "en": {
        "title": "Privacy and cookies · Pets", "back": "← Back to the game", "h1": "🔒 Privacy and cookies",
        "body": """<p>Pets is a free game. Here we explain, in plain words, what data it uses and why. Controller: <b>H. Artacho</b> · contact: <a href="mailto:{contact}">{contact}</a></p>
<h2>What data we keep</h2><ul>
<li><b>Your account:</b> email, alias and password (stored encrypted: nobody can see it). If you play as a guest, we keep no email.</li>
<li><b>Your game:</b> your pets, moments, purchases, diary, friendships and 🔔 inbox messages.</li>
<li><b>Messages between friends:</b> the short texts sent between friend pets. Only the person who receives them can see them (and the administration if someone reports them), and they delete themselves after 30 days.</li>
<li><b>Language</b> and game settings.</li>
<li><b>Daily play time,</b> only to kindly warn you if you have been playing for a long while. Only the administration sees it.</li>
<li><b>Device alerts:</b> if you turn them on, we keep the permission your browser gives us to send them.</li>
<li>Like any web server, technical logs may keep your IP address for a limited time. We also use it, in memory only, to limit abuse.</li></ul>
<h2>What we use it for</h2><p>Only so you can play: sign in, care for your pets, meet other players and send you the game's emails (confirm your account, reset your password and warn you if your pet needs attention). We run no advertising or behaviour analytics, and we do not sell or hand over your data.</p>
<h2>Who it is shared with</h2><p>Nobody, except the service that sends the game's emails. Other players only see your alias and your pet's public details in the Square.</p>
<h2>Cookies</h2><p>We use <b>a single technical cookie</b>: the session one, which keeps your account signed in (up to 30 days). Your browser also stores game preferences (language, sound, folded sections or a friend code). All of it is essential to play and is not used to track you, so we do not need to ask for permission.</p>
<h2>How long</h2><ul><li>As long as you have the account. You can delete it whenever you like from ☰ → “Delete my account”.</li>
<li>Guest accounts that are not opened for 14 days are deleted automatically, with their pet.</li>
<li>Deleting the account removes your data. The activity counts that remain are not linked to you.</li></ul>
<h2>Your rights</h2><p>You can ask what data we hold about you, to correct it or to have it deleted. You delete the account yourself in the game; for anything else, write to <a href="mailto:{contact}">{contact}</a>. If you think we have not answered properly, you can complain to the Spanish Data Protection Agency (aepd.es).</p>
<h2>Children</h2><p>The game is for everyone. If you are under 14, ask your parent or guardian before creating an account with your email. As a guest no email is needed.</p>
<h2>Changes</h2><p>If we change something important, we will tell you in the game.</p>""",
    },
}


def render(lang: str) -> str:
    lang = lang if lang in TEXT else "es"
    t = TEXT[lang]
    langs = " ".join(f'<a href="/privacidad?lang={code}">{code.upper()}</a>' if code != lang else f"<b>{code.upper()}</b>" for code in TEXT)
    head = rules.HEAD.format(lang=lang, title=t["title"], back=t["back"], h1=t["h1"], langs=langs)
    return head + t["body"].format(contact=CONTACT) + "\n</main></body></html>"
