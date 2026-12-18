"""Empireo design v2, phase 3: identity. Three type systems on the real screens, a mono comparison, and marks.

Run `python3 design/v2/identity.py`; it writes `design/v2/identity.html`. Every family is OFL and served from
Google Fonts, so each can ship as a webfont and be embedded in a desktop app.
"""

from __future__ import annotations

import math

import build as b
import screens as s
from build import HEAD, e

FONTS = (
    "https://fonts.googleapis.com/css2?family=Archivo:ital,wdth,wght@0,62..125,100..900;1,62..125,100..900"
    "&family=Libre+Caslon+Display&family=Libre+Caslon+Text:ital,wght@0,400;0,700;1,400"
    "&family=Libre+Franklin:ital,wght@0,100..900;1,100..900&family=Alegreya:ital,wght@0,400..900;1,400..900"
    "&family=Alegreya+SC:wght@400;500;700&family=Alegreya+Sans:ital,wght@0,400;0,500;0,700;1,400"
    "&family=Chivo+Mono:wght@400;500&family=JetBrains+Mono:wght@400;500&family=IBM+Plex+Mono:wght@400;500&display=swap"
)

TYPE = [
    {
        "id": "t1", "name": "Afiche", "faces": "Archivo · Chivo Mono",
        "roles": [("Títulos", "Archivo, ancho 68 %, peso 800"), ("Lectura y UI", "Archivo 400 / 500"), ("Etiquetas", "Archivo 600, mayúsculas"), ("Código", "Chivo Mono")],
        "origin": "Omnibus-Type, Buenos Aires. Archivo y Chivo Mono son de la misma fundidora, con un eje de ancho de 62 a 125 %.",
        "for": "La línea del afiche: títulos condensados y pesados sobre negro. Una sola familia para todo, así que la interfaz queda muy uniforme y muy clara.",
        "against": "Pierde la voz de libro: un statement largo se lee como interfaz, no como texto.",
    },
    {
        "id": "t2", "name": "Barroca", "faces": "Libre Caslon · Libre Franklin · Chivo Mono",
        "roles": [("Títulos", "Libre Caslon Display 400"), ("Lectura", "Libre Caslon Text"), ("UI y etiquetas", "Libre Franklin 400 / 500 / 600"), ("Código", "Chivo Mono")],
        "origin": "Impallari Type, Rosario. Caslon es un tipo de la década de 1720: barroco de verdad, no una cita.",
        "for": "Alto contraste en títulos y una sans neutra en la interfaz: lo que se lee suena a página impresa y lo que se opera no distrae.",
        "against": "La versión Display tiene un solo peso: no hay negrita para títulos, la jerarquía sale solo del tamaño.",
    },
    {
        "id": "t3", "name": "Alegreya ajustada", "faces": "Alegreya · Alegreya Sans · Alegreya SC · Chivo Mono",
        "roles": [("Títulos", "Alegreya 800, tracking cerrado"), ("Lectura", "Alegreya 400"), ("UI", "Alegreya Sans"), ("Etiquetas", "Alegreya SC"), ("Código", "Chivo Mono")],
        "origin": "Huerta Tipográfica, Argentina. Es lo que la app usa hoy, con los títulos más pesados y la escala más marcada.",
        "for": "Continuidad total y versalitas reales para las etiquetas. Es la más literaria de las tres.",
        "against": "Es la que hoy no te termina de cerrar: el cambio es de grado, no de carácter.",
    },
]

MONOS = [("Chivo Mono", "la actual; misma fundidora que Archivo"), ("JetBrains Mono", "más ancha, ceros con punto"), ("IBM Plex Mono", "serifas en i, l, r")]


def themed(html: str, theme: str) -> str:
    return html.replace('class="screen B ', f'class="screen ty {theme} B ')


def specimen(t: dict) -> str:
    roles = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in t["roles"])
    return (
        f'<aside class="spec ty {t["id"]}"><p class="sp-big" aria-hidden="true">Ag</p>'
        f'<h3 class="sp-title">{e(s.BLOCK["title"])}</h3>'
        f'<p class="sp-read">{e(s.BLOCK["detail"])}</p>'
        '<p class="sp-ui">Modules 988 · Catalog · History 67 · Trust · Proposals 1</p>'
        '<p class="sp-label">Merkle root · índice viajero · trust root</p>'
        f'<p class="sp-mono">sha256:{b.bare(HEAD["digest"])[:28]}…</p>'
        f'<dl class="sp-roles">{roles}</dl>'
        f'<p class="sp-note">{e(t["origin"])}</p>'
        f'<p class="sp-note"><b>A favor.</b> {e(t["for"])}</p><p class="sp-note"><b>En contra.</b> {e(t["against"])}</p></aside>'
    )


def type_sets() -> str:
    overview = b.overview_parts()
    block = s.block()
    out = []
    for i, t in enumerate(TYPE, 1):
        shots = (
            themed(b.shell_b(False, f'{t["name"]} · Overview', "Overview", *overview), t["id"])
            + themed(b.shell_b(False, f'{t["name"]} · Block', "Modules", *block), t["id"])
            + themed(b.shell_b(True, f'{t["name"]} · Block', "Modules", *block), t["id"])
        )
        out.append(
            f'<div class="set" id="{t["id"]}"><h2>{i} · {e(t["name"])}</h2><p class="muted">{e(t["faces"])}</p>'
            f'<div class="canvas">{specimen(t)}{shots}</div></div>'
        )
    return "".join(out)


def mono_block() -> str:
    rows = "".join(
        f'<div class="monorow" style="font-family:\'{name}\',monospace"><p class="mn-name">{name}<span>{note}</span></p>'
        f'<p>sha256:{b.bare(HEAD["digest"])}</p><p>{e(b.PULL)}</p><p>0O 1lI 8B 5S · dd5813c72a15 · c0c01102eae5 · {{ }} [ ] -> != &lt;=</p></div>'
        for name, note in MONOS
    )
    return f'<div class="set" id="mono"><h2>Monoespaciada</h2><p class="muted">Para digests, comandos y contadores. Las tres al mismo tamaño.</p><div class="monos">{rows}</div></div>'


# ——— Marks ———
def svg(inner: str, size: int, label: str = "") -> str:
    aria = f'role="img" aria-label="{label}"' if label else 'aria-hidden="true"'
    return f'<svg class="mk" viewBox="0 0 64 64" width="{size}" height="{size}" {aria}>{inner}</svg>'


def rays(n: int, r1: float, r2: float, width: float, offset: float = 0.0) -> str:
    lines = []
    for i in range(n):
        a = 2 * math.pi * (i + offset) / n - math.pi / 2
        c, sn = math.cos(a), math.sin(a)
        lines.append(f"M{32 + r1 * c:.2f} {32 + r1 * sn:.2f}L{32 + r2 * c:.2f} {32 + r2 * sn:.2f}")
    return f'<path d="{"".join(lines)}" fill="none" stroke="currentColor" stroke-width="{width}" stroke-linecap="round"/>'


def mark_rosa(small: bool = False) -> str:
    """Three tiers of rays around a point of light: the rose of the last cantos, drawn as radiance."""
    if small:
        return rays(8, 15, 26, 6.4) + '<circle cx="32" cy="32" r="7.500" fill="var(--brand)"/>'
    return (
        rays(12, 10.5, 15, 3.0) + rays(20, 19, 23.5, 2.5, 0.5) + rays(30, 27, 30.5, 1.9)
        + '<circle cx="32" cy="32" r="4.600" fill="var(--brand)"/>'
    )


def mark_diez(small: bool = False) -> str:
    """A tetractys: nine paper points and one red at the apex. Nine spheres and the Empyrean; blocks to a root."""
    rows, step, r = (3, 19.0, 6.6) if small else (4, 14.6, 4.9)
    h = step * math.sin(math.pi / 3)
    top = 32 - h * (rows - 1) / 2 - (0.5 if small else 0)
    dots = []
    for i in range(rows):
        for j in range(i + 1):
            x, y = 32 + (j - i / 2) * step, top + i * h
            fill = "var(--brand)" if i == 0 else "currentColor"
            dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{fill}"/>')
    return "".join(dots)


def mark_e(small: bool = False) -> str:
    """A lowercase e as one stroke, with the red point in its eye."""
    w, r = (11.5, 21.0) if small else (9.0, 22.0)
    a = math.radians(38)
    ex, ey = 32 + r * math.cos(a), 32 + r * math.sin(a)
    eye = 20.2 if small else 20.4
    return (
        f'<path d="M{32 - r:.2f} 32H{32 + r:.2f}A{r} {r} 0 1 0 {ex:.2f} {ey:.2f}" fill="none" stroke="currentColor" stroke-width="{w}"/>'
        f'<circle cx="32" cy="{eye}" r="{3.6 if small else 4.6}" fill="var(--brand)"/>'
    )


def existing(small: bool = False) -> str:
    raw = b.svg_file("mark-s-on-pitch.svg" if small else "mark-m-on-pitch.svg", "mk")
    return raw


MARKS = [
    ("anillos", "Anillos", "La marca de hoy: anillos del Empíreo alrededor de un punto. Compite como una más.", None,
     "Ya está en la app y se entiende. Es la menos nueva, y a 16 px los anillos se empastan."),
    ("rosa", "Rosa", "Tres órdenes de rayos alrededor de un punto de luz: la rosa del final del Paraíso dibujada como resplandor.", mark_rosa,
     "Es la más viva: los tres órdenes pueden girar en sentidos opuestos y servir de loader. Es la más cercana a los anillos de hoy."),
    ("diez", "Diez", "Una tetraktys: nueve puntos de papel y uno rojo en el vértice. Nueve esferas y el Empíreo; o bloques que recalculan a un root.", mark_diez,
     "La más simple y la que mejor cuenta el producto. A 16 px necesita su versión de seis puntos."),
    ("e", "Ojo", "Una e minúscula de un solo trazo con el punto rojo en el ojo.", mark_e,
     "La que mejor aguanta 16 px y la más obvia como favicon. Junto al nombre repite la e: funciona sola, no en lockup."),
]


def draw(mid: str, fn, size: int, small: bool = False) -> str:
    if fn is None:
        raw = existing(small)
        return raw.replace('class="mk"', f'class="mk" style="width:{size}px;height:{size}px"', 1)
    return svg(fn(small), size)


def mark_card(mid: str, name: str, concept: str, fn, verdict: str) -> str:
    ladder = "".join(
        f'<span class="rung">{draw(mid, fn, px, px <= 24)}<small>{px}</small></span>' for px in (96, 48, 32, 24, 16)
    )
    words = "".join(
        f'<span class="lockup">{draw(mid, fn, 30)}<span class="word {t["id"]}">Empireo</span></span>' for t in TYPE
    )
    tab = f'<span class="tab">{draw(mid, fn, 16, True)}<span>simulacion · Empireo</span></span>'
    return (
        f'<article class="markcard" id="mark-{mid}"><div class="hero">{draw(mid, fn, 220)}</div>'
        f'<div class="about"><h3>{e(name)}</h3><p class="concept">{e(concept)}</p><p class="muted">{e(verdict)}</p></div>'
        f'<div class="ladder">{ladder}</div>'
        f'<div class="uses"><span class="appicon">{draw(mid, fn, 76)}</span>{tab}</div>'
        f'<div class="lockups">{words}</div></article>'
    )


def marks() -> str:
    cards = "".join(mark_card(*m) for m in MARKS)
    return (
        '<div class="set" id="marcas"><h2>Marca</h2>'
        '<p class="muted">Cuatro candidatas. Cada una a cinco tamaños (bajo 24 px usa su dibujo simplificado), como ícono de app, en una pestaña, y junto al nombre en las tres tipografías.</p>'
        f'<div class="marks">{cards}</div></div>'
    )


def page() -> str:
    css = b.CSS + (b.HERE / "screens.css").read_text() + (b.HERE / "identity.css").read_text()
    nav = "".join(f'<a href="#{t["id"]}">{e(t["name"])}</a>' for t in TYPE) + '<a href="#mono">Monoespaciada</a><a href="#marcas">Marca</a>'
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Empireo · v2 · identidad</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<style>{css}</style></head>
<body>
<div class="doc">
  <h1>Tipografía y marca</h1>
  <p class="lede">Tres sistemas tipográficos puestos sobre las mismas pantallas, y cuatro marcas. Todas las familias tienen licencia abierta (OFL) y son de fundidoras argentinas.</p>
</div>
<nav class="jump" aria-label="Secciones">{nav}</nav>
{type_sets()}
{mono_block()}
{marks()}
<script>{s.JS}</script>
</body></html>
"""


if __name__ == "__main__":
    out = b.HERE / "identity.html"
    out.write_text(page())
    print(f"wrote {out} ({out.stat().st_size} bytes)")
