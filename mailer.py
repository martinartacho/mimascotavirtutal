from __future__ import annotations

import logging
import os
import smtplib
from collections.abc import Callable
from email.message import EmailMessage

log = logging.getLogger("mascotas2.mail")

Mailer = Callable[[str, str, str], None]


def smtp_mailer(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = os.environ.get("MASCOTAS2_MAIL_FROM", "Mascotas <hola@artacho.org>")
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(os.environ.get("MASCOTAS2_SMTP_HOST", "127.0.0.1"), int(os.environ.get("MASCOTAS2_SMTP_PORT", "25")), timeout=20) as smtp:
            user = os.environ.get("MASCOTAS2_SMTP_USER")
            if user:
                smtp.starttls()
                smtp.login(user, os.environ["MASCOTAS2_SMTP_PASSWORD"])
            smtp.send_message(msg)
    except Exception:
        log.exception("mail to a user could not be sent")


TEXT = {
    "verify": {
        "es": ("Confirma tu correo en Mascotas", "Hola,\n\nPara activar tu cuenta abre este enlace (vale 24 horas):\n\n{link}\n\nSi no has creado tú la cuenta, ignora este correo.\n"),
        "ca": ("Confirma el teu correu a Mascotes", "Hola,\n\nPer activar el teu compte obre aquest enllaç (val 24 hores):\n\n{link}\n\nSi no has creat tu el compte, ignora aquest correu.\n"),
        "en": ("Confirm your email on Pets", "Hello,\n\nTo activate your account open this link (valid for 24 hours):\n\n{link}\n\nIf you did not create the account, ignore this email.\n"),
    },
    "reset": {
        "es": ("Recupera tu contraseña de Mascotas", "Hola,\n\nPara elegir una contraseña nueva abre este enlace (vale 1 hora):\n\n{link}\n\nSi no lo has pedido tú, ignora este correo.\n"),
        "ca": ("Recupera la teva contrasenya de Mascotes", "Hola,\n\nPer triar una contrasenya nova obre aquest enllaç (val 1 hora):\n\n{link}\n\nSi no ho has demanat tu, ignora aquest correu.\n"),
        "en": ("Recover your password on Pets", "Hello,\n\nTo choose a new password open this link (valid for 1 hour):\n\n{link}\n\nIf you did not ask for it, ignore this email.\n"),
    },
    "delete": {
        "es": ("Confirma que quieres borrar tu cuenta de Mascotas", "Hola,\n\nHas pedido borrar tu cuenta. Para continuar abre este enlace (vale 1 hora) y pulsa el botón rojo:\n\n{link}\n\nTus mascotas pasarán a la protectora, donde otros jugadores podrán adoptarlas. Si no lo has pedido tú, ignora este correo: no se borrará nada.\n"),
        "ca": ("Confirma que vols esborrar el teu compte de Mascotes", "Hola,\n\nHas demanat esborrar el teu compte. Per continuar obre aquest enllaç (val 1 hora) i prem el botó vermell:\n\n{link}\n\nLes teves mascotes passaran a la protectora, on altres jugadors podran adoptar-les. Si no ho has demanat tu, ignora aquest correu: no s'esborrarà res.\n"),
        "en": ("Confirm that you want to delete your Pets account", "Hello,\n\nYou asked to delete your account. To continue open this link (valid for 1 hour) and press the red button:\n\n{link}\n\nYour pets will go to the shelter, where other players can adopt them. If you did not ask for this, ignore this email: nothing will be deleted.\n"),
    },
    "adopt": {
        "es": ("Una mascota te espera en Mascotas", "Hola,\n\nCreaste tu cuenta en Mascotas, pero todavía no has adoptado a tu mascota. En la protectora hay una esperando casa: adoptarla es gratis y te llevas una paga de ratos para empezar.\n\nAdóptala aquí:\n\n{link}\n\nSi no quieres recibir estos avisos, desactívalos en el menú ☰ → «Avisos por correo» (o ignora este correo: no te escribiremos más de dos veces).\n"),
        "ca": ("Una mascota t'espera a Mascotes", "Hola,\n\nVas crear el teu compte a Mascotes, però encara no has adoptat la teva mascota. A la protectora n'hi ha una esperant casa: adoptar-la és gratis i et dones una paga d'estones per començar.\n\nAdopta-la aquí:\n\n{link}\n\nSi no vols rebre aquests avisos, desactiva'ls al menú ☰ → «Avisos per correu» (o ignora aquest correu: no t'escriurem més de dues vegades).\n"),
        "en": ("A pet is waiting for you on Pets", "Hello,\n\nYou created your Pets account but you have not adopted your pet yet. One is waiting for a home at the shelter: adopting is free and you get a pay of moments to start.\n\nAdopt it here:\n\n{link}\n\nIf you do not want these emails, turn them off in the ☰ menu → “Email alerts” (or just ignore this one: we will not write more than twice).\n"),
    },
    "late": {
        "es": ("{name} necesita atención en Mascotas", "Hola,\n\nHace más de dos días que nadie atiende a {name} y, si sigue así, enfermará. Entra y échale un vistazo:\n\n{link}\n\nSi vas a estar fuera unos días, puedes mandarla de vacaciones desde 🏘️ Lugares → 🏖️ Vacaciones.\nSi no quieres recibir estos avisos, desactívalos en el menú ☰ → «Avisos por correo».\n"),
        "ca": ("{name} necessita atenció a Mascotes", "Hola,\n\nFa més de dos dies que ningú no atén {name} i, si continua així, emmalaltirà. Entra i dóna-li un cop d'ull:\n\n{link}\n\nSi has de ser fora uns dies, pots enviar-la de vacances des de 🏘️ Llocs → 🏖️ Vacances.\nSi no vols rebre aquests avisos, desactiva'ls al menú ☰ → «Avisos per correu».\n"),
        "en": ("{name} needs attention on Pets", "Hello,\n\nNobody has looked after {name} for more than two days and, if it goes on, it will fall ill. Come and have a look:\n\n{link}\n\nIf you are going away for a few days, you can send it on holiday from 🏘️ Places → 🏖️ Holidays.\nIf you do not want these emails, turn them off in the ☰ menu → “Email alerts”.\n"),
    },
}


def compose(kind: str, lang: str | None, link: str, **extra: str) -> tuple[str, str]:
    subject, body = TEXT[kind][lang if lang in ("es", "ca", "en") else "es"]
    return subject.format(**extra), body.format(link=link, **extra)
