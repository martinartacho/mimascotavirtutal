"""Filter for the free-text chat: swear words, links, contact data. The word list is a starting point to be reviewed."""
from __future__ import annotations

import re
import unicodedata

REFUSED = "Ese mensaje no se puede enviar: no uses palabras malsonantes, enlaces ni datos de contacto."

_RAW_BAD = """
puta puto putas putos putada puton cabron cabrona cabrones gilipollas gilipolla joder jodete jodido coño cojones mierda
mierdas polla pollas verga pene vagina tetas culo follar folla follando follame mamada mamon marica maricon maricones
zorra zorras guarra guarro imbecil imbeciles idiota idiotas estupido estupida subnormal subnormales retrasado retrasada
mongolo mongola capullo capulla hijoputa hdp ptm violar violador matar matarte matate muerete suicidate suicidio
sexo sexual porno porn pornografia desnudo desnuda nazi hitler negrata sudaca moro panchito
merda merdes collons cony cabro fotre fotut malparit gilipolles imbècil idiotes
fuck fucking fucker shit shitty bitch cunt dick dickhead asshole bastard whore slut nigger nigga faggot retard retarded
rape rapist kill suicide kys penis boobs nude naked sex
whatsapp wasap guasap telegram instagram insta snapchat tiktok discord facebook skype
"""
_LEET = str.maketrans("013457@$", "oieastas")


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def _collapse(word: str) -> str:
    return re.sub(r"(.)\1+", r"\1", word)


BAD = {_collapse(_fold(w)) for w in _RAW_BAD.split()}
_LINK = re.compile(r"(https?:|www\.|\b[a-z0-9-]+\.(com|es|org|net|cat|io|me|ly|gl|xyz|info|tk|co|eu)\b)")


def _candidates(text: str) -> set[str]:
    tokens = re.findall(r"[a-z]+", _fold(text).translate(_LEET))
    out = set(tokens)
    run: list[str] = []
    for tok in tokens + [""]:
        if len(tok) == 1:
            run.append(tok)
            continue
        if len(run) >= 3:
            out.add("".join(run))
        run = []
    return out | {_collapse(w) for w in out}


def check(text: str) -> str:
    """Empty text = allowed; otherwise the (generic) reason it is refused."""
    low = text.lower()
    if _LINK.search(low) or "@" in low and re.search(r"\w@\w", low):
        return REFUSED
    if len(re.sub(r"\D", "", text)) >= 6:
        return REFUSED
    if _candidates(text) & BAD:
        return REFUSED
    return ""
