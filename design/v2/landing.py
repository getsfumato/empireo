"""Phase 6: the landing and sign-in, on the engraved direction the user chose.

Run `python3 -I art.py` first (it prepares art/ from the public-domain sources), then `python3 landing.py`.
The copy is a proposal built on "brain as a service": short, and free of protocol words. It replaces the app's
current `Landing.tagline` and `Landing.lede`. Nothing here is a metric, a quote or a customer.
"""

import json

import brand
import build as b
import more
import plate
import screens as s
from build import e

ES = json.loads((b.HERE.parent.parent / "apps" / "web" / "messages" / "es.json").read_text())
SIGN_IN, SIGN_UP = ES["Landing"]["signIn"], ES["Landing"]["signUp"]
TITLE = "Brain as a service."
LEDE = "Lo que sabés, listo para compartir."
# what you do with it, in three verbs: plate, its alt text, the verb, one sentence
BEATS = [
    ("judith", "Una mujer mira hacia abajo con el ceño fruncido, grabada en líneas",
     "Juntalo.", "Tus apuntes, tus documentos y tus fuentes, en un brain."),
    ("medusa", "Un rostro que grita sobre un escudo redondo, grabado en líneas",
     "Compartilo.", "Con una persona, con tu equipo o con todos. Vos elegís."),
    ("wound", "Una mano guía a otra hasta tocar una herida, grabadas en líneas",
     "Comprobalo.", "Cada dato muestra de dónde salió."),
]
PLATES = [
    ("judith", "Judit", "A partir de Caravaggio, Judit y Holofernes, c. 1599. Detalle."),
    ("medusa", "Medusa", "A partir de Caravaggio, Medusa, c. 1597. La pintó sobre un escudo."),
    ("wound", "La herida", "A partir de Caravaggio, La incredulidad de Santo Tomás, 1601–02. Detalle."),
]
def nav() -> str:
    return (
        f'<header class="nav"><a class="wordmark" href="#" aria-label="empireo">{b.LOCKUP}</a><span class="spacer"></span>'
        f'<a class="lang" href="#" lang="en">English</a><a href="#">{e(SIGN_IN)}</a></header>'
    )


def cta() -> str:
    return f'<div class="cta"><a class="btn lg primary" href="#">{e(SIGN_UP)}</a><a class="btn lg ghost" href="#">{e(SIGN_IN)}</a></div>'


def hero() -> str:
    return (
        f'<section class="hero"><div class="art">{plate.plate(gl=True)}</div><div class="copy">'
        f'<h1 class="tag" lang="en">{e(TITLE)}</h1><p class="lede">{e(LEDE)}</p>{cta()}</div></section>'
    )


def beats() -> str:
    rows = "".join(
        f'<section class="beat"><figure class="fig"><img src="art/{name}.svg" alt="{e(alt)}"></figure>'
        f'<div><h2 class="title">{e(title)}</h2><p class="say">{e(say)}</p></div></section>'
        for name, alt, title, say in BEATS
    )
    return f'<div class="beats">{rows}</div>'


def close() -> str:
    return (
        f'<section class="close"><div class="art">{plate.plate()}</div><h2 class="title">Publicá tu primer brain.</h2>{cta()}</section>'
        f'<footer class="foot">{brand.lockup()}<span lang="en">BaaS · Brain as a service</span><span>Láminas: Gustave Doré, 1868, y grabados a partir de Caravaggio. Dominio público.</span>'
        f'<span class="spacer"></span><a href="#" lang="en">English</a><a href="#">{e(SIGN_IN)}</a></footer>'
    )


def frame(mobile: bool, label: str, body: str, cls: str = "") -> str:
    size = "m" if mobile else "d"
    return f'<article class="screen L {cls} {size}" data-name="{e(label)} · {"390" if mobile else "1440"}">{body}</article>'


def landing(mobile: bool) -> str:
    return frame(mobile, "Landing", nav() + hero() + beats() + close())


def sheet() -> str:
    figs = "".join(
        f'<figure><img src="art/{name}.svg" alt=""><figcaption><b>{e(title)}</b>{e(note)}</figcaption></figure>'
        for name, title, note in PLATES
    )
    return frame(False, "Láminas", figs, "sheet")


def signin(mobile: bool) -> str:
    form = (
        f'<div class="clerk"><h1>{e(SIGN_IN)}</h1><p>Entrá a tus proyectos y a los brains que publicaste.</p>'
        f'<div class="form">{more.field("Correo electrónico", more.text(attrs="autocomplete=email"))}'
        f'<button class="btn lg primary" type="button">Continuar</button></div>'
        f'<p class="alt">¿No tenés cuenta? <a href="#">{e(SIGN_UP)}</a></p></div>'
    )
    side = f'<div class="side"><a class="wordmark" href="#" aria-label="empireo">{b.LOCKUP}</a><div class="art">{plate.plate()}</div></div>'
    return frame(mobile, "Sign in", f'{side}<div class="door">{form}</div>', "signin")


def sets() -> list[tuple[str, str, str, list[str]]]:
    return [
        (
            "landing", "Landing",
            "El grabado de Doré en el hero y tres verbos, cada uno con su lámina. El texto es una propuesta: conocimiento que se comparte.",
            [landing(False), landing(True)],
        ),
        (
            "plates", "Láminas",
            "Las tres pinturas pasadas a grabado de líneas: el ancho de cada línea sigue la luz y las líneas se curvan con la forma. Son vectores.",
            [sheet()],
        ),
        (
            "signin", "Sign in",
            "El formulario es el componente de Clerk tematizado con los tokens; los métodos de ingreso que muestre dependen de su configuración.",
            [signin(False), signin(True)],
        ),
    ]


SKIP = "const skip = '.pop, .tabs, .seg, .sidenav';"
assert SKIP in s.JS
JS = s.JS.replace(SKIP, "const skip = '.pop, .tabs, .seg, .sidenav, .art';") + plate.JS + plate.GL_JS


def page() -> str:
    b.LOCKUP, b.MARK = brand.lockup(), brand.inline(64, small=False, cls="mark")
    all_sets = sets()
    jump = "".join(f'<a href="#{sid}">{e(title)}</a>' for sid, title, _, _ in all_sets)
    body = "".join(
        f'<div class="set" id="{sid}"><h2>{e(title)}</h2><p class="muted">{e(note)}</p><div class="canvas">{"".join(screens)}</div></div>'
        for sid, title, note, screens in all_sets
    )
    css = b.CSS + "".join((b.HERE / name).read_text() for name in ("screens.css", "type.css", "brand.css", "ui.css", "landing.css", "motion.css")) + brand.ORBIT_CSS + plate.css()
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>empireo · v2 · landing</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:ital,wdth,wght@0,62..125,100..900;1,62..125,100..900&family=Chivo+Mono:wght@400;500&display=swap">
<style>{css}</style></head>
<body>
<div class="doc">
  <h1>empireo, la landing</h1>
  <p class="lede">La landing sobre el grabado, a 1440 y 390, con el mensaje corto. Todo el arte es de dominio público: la lámina del Empíreo de Gustave Doré (1868), vectorizada, y tres pinturas de Caravaggio pasadas a grabado de líneas.</p>
</div>
<nav class="jump" aria-label="Secciones">{jump}</nav>
{body}
<script>{JS}</script>
</body></html>
"""


if __name__ == "__main__":
    out = b.HERE / "landing.html"
    out.write_text(page())
    print(f"wrote {out} ({out.stat().st_size} bytes)")
