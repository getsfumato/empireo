"""The landing and sign-in. The landing is the one built in apps/web (app/[locale]/page.tsx), drawn at 1440 and 390.

Run `python3 -I art.py` first (it prepares art/ from the public-domain sources), then `python3 landing.py`.
The copy comes from the app's Spanish messages (`Landing` in apps/web/messages/es.json), so the mock cannot drift
from it. The example brain is invented and says so: nothing here is a metric, a quote or a customer. The prices are the plan catalogue's
(apps/web/lib/plans.json).
"""

import json

import brand
import build as b
import more
import plate
import screens as s
from build import chip, e

WEB = b.HERE.parent.parent / "apps" / "web"
ES = json.loads((WEB / "messages" / "es.json").read_text())
PLANS = ES["Plans"]
CATALOGUE = json.loads((WEB / "lib" / "plans.json").read_text())
L = ES["Landing"]
SIGN_IN, SIGN_UP = L["signIn"], L["signUp"]
# the invented example of the hero: the same names and counts as the page
BRAIN = ("nordia", "support", "handbook", 24)
MODULES = [("canonical", 38), ("episodic", 14), ("semantic", 212), ("procedural", 27), ("provenance", 506)]
COMMITS = [
    ("c41e09a7", "authorized", 797, "30 nov 2026"),
    ("7d2b5f13", "authorized", 781, "24 nov 2026"),
    ("e9a06c58", "authorized", 764, "17 nov 2026"),
    ("3f8817d2", "unsigned", 752, "10 nov 2026"),
    ("a05c9e41", "authorized", 740, "3 nov 2026"),
]
# the three ways to host: key, engraving, its natural size, who keeps the brains, who runs the runtime
WAYS = [
    ("all", "judith", 800, 1106, True, True),
    ("brains", "medusa", 800, 836, True, False),
    ("runtime", "wound", 800, 800, False, True),
]
PLATES = [
    ("judith", "Judit", "A partir de Caravaggio, Judit y Holofernes, c. 1599. Detalle."),
    ("medusa", "Medusa", "A partir de Caravaggio, Medusa, c. 1597. La pintó sobre un escudo."),
    ("wound", "La herida", "A partir de Caravaggio, La incredulidad de Santo Tomás, 1601–02. Detalle."),
]


def count(key: str, n: int) -> str:
    return e(L["demo"][key].replace("{count}", str(n)))


def nav() -> str:
    return (
        f'<header class="nav"><a class="wordmark" href="#" aria-label="Empireo">{b.LOCKUP}</a>'
        f'<a class="opt" href="#">{e(L["pricing"]["nav"])}</a><span class="spacer"></span>'
        f'<a class="lang" href="#" lang="en"><span class="full">English</span><span class="abbr">EN</span></a><a href="#">{e(SIGN_IN)}</a>'
        f'<a class="btn primary" href="#">{e(SIGN_UP)}</a></header>'
    )


def demo(show: str = "brain") -> str:
    d = L["demo"]
    owner, project, name, snapshots = BRAIN
    tabs = "".join(
        f'<button type="button" role="tab" aria-selected="{"true" if key == show else "false"}">{e(d["tabs"][key])}</button>'
        for key in ("brain", "history", "block")
    )
    modules = "".join(
        f'<li><b lang="en">{key}</b><span>{e(d["modules"][key])}</span><span class="num">{count("blocks", n)}</span></li>' for key, n in MODULES
    )
    commits = "".join(
        f'<li><b class="mono">{digest}</b><span>{chip(state, "ok" if state == "authorized" else "warn")}{chip("head") if i == 0 else ""}</span>'
        f'<span class="num">{count("blocks", n)} · {day}</span></li>'
        for i, (digest, state, n, day) in enumerate(COMMITS)
    )
    brain = (
        f'<div class="view brain"><div class="verdicts">'
        f'<div><p class="k">{e(d["integrity"])} {chip(d["intact"], "ok")}</p><p class="why">{e(d["integrityWhy"])}</p></div>'
        f'<div><p class="k">{e(d["authenticity"])} {chip("authorized", "ok")}</p><p class="why">{e(d["authenticityWhy"])}</p></div>'
        f'</div><ul class="rows">{modules}</ul></div>'
    )
    history = f'<div class="view history"><ul class="rows">{commits}</ul><p class="viewnote">{e(d["historyNote"])}</p></div>'
    fact = (
        f'<div class="view fact"><div class="evidence"><p class="k">{chip("semantic")} {chip("fact")} <span class="mono">5b1e7c9024ad</span></p>'
        f'<p class="statement">{e(d["statement"])}</p>'
        f'<p class="why">{e(d["cites"])} <span class="mono">refund-policy.pdf</span> · application/pdf · 212 KB · {e(d["signedBy"])} @nordia</p></div>'
        f'<ul class="rows" lang="en"><li><b>derivation</b><span><span class="mono">d27a41f6</span> · {e(d["derived"])} <span class="mono">90be3c15</span></span><span class="num">17 nov 2026</span></li>'
        f'<li><b>validation</b><span><span class="mono">6c03e8b9</span> {chip("validated", "ok")}</span><span class="num">17 nov 2026</span></li></ul>'
        f'<p class="viewnote">{e(d["blockNote"])}</p></div>'
    )
    return (
        f'<figure class="demo"><div class="demohead"><span class="path">{owner} <i>/</i> {project} <i>/</i> <b>{name}</b></span>'
        f'{chip(d["public"])}<span class="spacer"></span><span class="demonote">{count("snapshots", snapshots)}</span></div>'
        f'<div class="demotabs" role="tablist" aria-label="{e(d["tabs"]["label"])}">{tabs}</div>'
        f'{brain}{history}{fact}<figcaption>{e(d["caption"])}</figcaption></figure>'
    )


def hero(show: str = "brain") -> str:
    cta = f'<div class="cta"><a class="btn lg primary" href="#">{e(SIGN_UP)}</a><a class="btn lg" href="#">{e(L["pricing"]["see"])}</a></div>'
    return (
        f'<section class="hero"><div class="herotop"><div class="art">{plate.plate(gl=True)}</div><div class="copy">'
        f'<h1 class="tag">{e(L["title"])}</h1><p class="lede">{e(L["lede"])}</p>{cta}</div></div>{demo(show)}</section>'
    )


def ways() -> str:
    w = L["ways"]

    def keeps(ours: bool, yours: str) -> str:
        return chip("Empireo", "host") if ours else chip(w[yours])

    rows = "".join(
        f'<li class="step"><figure><div class="fig {art}" role="img" aria-label="{e(w[key]["alt"])}" style="--ratio: {width} / {height}"></div></figure>'
        f'<div class="say"><h3>{e(w[key]["title"])}</h3>{"" if key == "brains" else chip(L["pricing"]["soon"])}<p>{e(w[key]["say"])}</p></div>'
        f'<dl class="facts"><dt>{e(w["brainsLabel"])}</dt><dd>{keeps(brains, "yoursBrains")}</dd>'
        f'<dt>{e(w["runtimeLabel"])}</dt><dd>{keeps(runtime, "yoursRuntime")}</dd></dl></li>'
        for key, art, width, height, brains, runtime in WAYS
    )
    return f'<section class="steps"><h2 class="sect title">{e(w["title"])}</h2><p class="sectlede">{e(w["lede"])}</p><ul>{rows}</ul></section>'


def pricing() -> str:
    p, plans = L["pricing"], CATALOGUE

    def usd(n: float) -> str:
        return "US$ " + (f"{n:.2f}".replace(".", ",") if n % 1 else str(n))

    def told(limits: dict) -> list[str]:
        out = []
        for name, n in limits.items():
            forms = PLANS["limit"][name]
            free = forms.split("=-1 {")[1].split("}")[0]
            other = forms.split("other {")[1].split("}")[0]
            out.append(free if n is None else other.replace("#", f"{n:,}".replace(",", ".")))
        return out

    def soon(x: dict) -> str:
        return "" if x["available"] else " " + chip(p["soon"])

    tiers = "".join(
        f'<li class="tier"><h3>{e(PLANS["name"][x["id"]])}{soon(x)}</h3><p class="price"><b>{usd(x["month"])}</b> <span>{e(p["per"])}</span></p>'
        f'<p class="year">{e(p["year"].replace("{price}", usd(x["year"])) if x["year"] else p["forever"])}</p><p class="what">{e(p["say"][x["id"]])}</p>'
        + '<ul class="has">'
        + "".join(f"<li>{e(line)}</li>" for line in told(x["limits"]) + ([p["stop"]] if x["id"] == "free" else [p["over"].replace("{price}", usd(plans["over"]["storage_gb"]))] if x["id"] == "registry" else []))
        + "</ul>"
        + (f'<a class="btn" href="#">{e(SIGN_UP)}</a>' if x["available"] else "")
        + "</li>"
        for x in plans["plans"]
    )
    extras = "".join(
        f'<div><dt>{e(p["addon"][x["id"]])}{soon(x)}</dt><dd>{e(" · ".join(told(x["limits"])))}</dd><dd class="cost">{e(p["plus"].replace("{price}", usd(x["month"])))}</dd></div>'
        for x in plans["addons"]
    ) + f'<div><dt>{e(p["dedicated"])}</dt><dd class="cost">{e(p["dedicatedPrice"].replace("{price}", usd(plans["dedicated_from"])))}</dd></div>'
    return (
        f'<section class="pricing"><h2 class="sect title">{e(p["title"])}</h2><p class="sectlede">{e(p["lede"])}</p><ul class="tiers">{tiers}</ul>'
        f'<h3 class="beyond">{e(p["more"])}</h3><dl class="extras">{extras}</dl></section>'
    )


def close() -> str:
    return (
        f'<section class="close"><div class="art">{plate.plate()}</div><h2 class="title">{e(L["close"])}</h2>'
        f'<div class="cta"><a class="btn lg primary" href="#">{e(SIGN_UP)}</a><a class="btn lg" href="#">{e(SIGN_IN)}</a></div></section>'
        f'<footer class="foot">{brand.lockup()}<span lang="en">{e(L["baas"])}</span><span>{e(L["credits"])}</span>'
        f'<span class="spacer"></span><a class="lang" href="#" lang="en">English</a><a href="#">{e(SIGN_IN)}</a></footer>'
    )


def frame(mobile: bool, label: str, body: str, cls: str = "", show: str = "brain") -> str:
    size = "m" if mobile else "d"
    return f'<article class="screen L {cls} {size}" data-show="{show}" data-name="{e(label)} · {"390" if mobile else "1440"}">{body}</article>'


def landing(mobile: bool) -> str:
    return frame(mobile, "Landing", nav() + hero() + ways() + pricing() + close())


def tab(mobile: bool, show: str) -> str:
    """The first screen with the example on another tab: the tab writes `data-show` on the page in the app."""
    label = L["demo"]["tabs"]["history" if show == "history" else "block"]
    return frame(mobile, f"Landing · {label}", nav() + hero(show), "tabbed", show)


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
    side = f'<div class="side"><a class="wordmark" href="#" aria-label="Empireo">{b.LOCKUP}</a><div class="art">{plate.plate()}</div></div>'
    return frame(mobile, "Sign in", f'{side}<div class="door">{form}</div>', "signin")


def sets() -> list[tuple[str, str, str, list[str]]]:
    return [
        (
            "landing", "Landing",
            "La rosa de Doré en rojo sobre el panel de un brain de ejemplo (inventado), las tres formas de alojar con su lámina, y los precios, que todavía son un placeholder.",
            [landing(False), landing(True)],
        ),
        (
            "tabs", "Las pestañas del ejemplo",
            "Historial y Un bloque: la misma primera pantalla con el panel en la otra pestaña. La pestaña elegida lleva la línea roja.",
            [tab(False, "history"), tab(True, "history"), tab(False, "block"), tab(True, "block")],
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
    arts = "".join(f".L .fig.{art} {{ --art: {plate.data_uri(art + '.svg')}; }}" for _, art, *_ in WAYS)
    jump = "".join(f'<a href="#{sid}">{e(title)}</a>' for sid, title, _, _ in all_sets)
    body = "".join(
        f'<div class="set" id="{sid}"><h2>{e(title)}</h2><p class="muted">{e(note)}</p><div class="canvas">{"".join(screens)}</div></div>'
        for sid, title, note, screens in all_sets
    )
    css = b.CSS + "".join((b.HERE / name).read_text() for name in ("screens.css", "type.css", "brand.css", "ui.css", "landing.css", "motion.css")) + brand.ORBIT_CSS + plate.css() + arts
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Empireo · v2 · landing</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@100..900&family=Geist+Mono:wght@400;500&display=swap">
<style>{css}</style></head>
<body>
<div class="doc">
  <h1>Empireo, la landing</h1>
  <p class="lede">La landing construida en la app, a 1440 y 390: alojá tu conocimiento, tres formas de hacerlo y sus precios. Todo el arte es de dominio público: la lámina del Empíreo de Gustave Doré (1868), vectorizada, y tres pinturas de Caravaggio pasadas a grabado de líneas.</p>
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
