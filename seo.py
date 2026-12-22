from __future__ import annotations

LANGS = ("es", "ca", "en")

PAGES = {
    "rules": {"es": "/normas?lang=es", "ca": "/normas?lang=ca", "en": "/normas?lang=en"},
    "privacy": {"es": "/privacidad?lang=es", "ca": "/privacitat?lang=ca", "en": "/privacy?lang=en"},
}

DESCRIPTION = {
    "rules": {
        "es": "Normas de Mascotas, el juego gratis para cuidar un gato, un perro o un conejo virtual: necesidades, súper, clínica, escuela y plaza.",
        "ca": "Normes de Mascotas, el joc gratuït per cuidar un gat, un gos o un conill virtual: necessitats, súper, clínica, escola i plaça.",
        "en": "Rules of Mascotas, the free game for looking after a virtual cat, dog or rabbit: needs, shop, clinic, school and square.",
    },
    "privacy": {
        "es": "Privacidad y cookies de Mascotas: qué datos guardamos, para qué y cómo borrarlos.",
        "ca": "Privacitat i galetes de Mascotas: quines dades guardem, per a què i com esborrar-les.",
        "en": "Privacy and cookies of Mascotas: what data we keep, why, and how to delete it.",
    },
}


def robots(base: str) -> str:
    return f"User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: {base}/sitemap.xml\n"


def sitemap(base: str) -> str:
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    out.append(f"<url><loc>{base}/</loc></url>")
    for paths in PAGES.values():
        for lang in LANGS:
            out.append(f"<url><loc>{base}{paths[lang]}</loc>" + "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{base}{paths[l]}"/>' for l in LANGS) + "</url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def head_tags(base: str, kind: str, lang: str) -> str:
    paths = PAGES[kind]
    tags = [f'<meta name="description" content="{DESCRIPTION[kind][lang]}">', f'<link rel="canonical" href="{base}{paths[lang]}">']
    tags += [f'<link rel="alternate" hreflang="{l}" href="{base}{paths[l]}">' for l in LANGS]
    tags.append(f'<link rel="alternate" hreflang="x-default" href="{base}{paths["es"]}">')
    return "".join(tags)


def inject(html: str, base: str, kind: str, lang: str) -> str:
    return html.replace("</title>", "</title>" + head_tags(base, kind, lang), 1)
