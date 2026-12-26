"""Empireo design v2, phase 2: the brain overview drawn two ways, desktop and phone, from the real fixtures.

Run `python3 design/v2/build.py`; it writes `design/v2/overview.html`. Every screen is a fixed-width `.screen`
element so the four of them can be imported into Figma as four frames in one pass (selector `.screen`).
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
FIX = HERE.parent / "fixtures" / "simulacion"
LOGO = HERE.parent / "brand" / "logo"


def load(name: str) -> dict:
    return json.loads((FIX / name).read_text())["data"]


HISTORY = load("history.json")
AUTH = load("auth-status.json")
TRUST = load("auth-trust-root.json")
TAGS = load("dist-tags.json")
PROJECT = load("project-show.json")

HEAD = HISTORY["snapshots"][0]
SNAPSHOT_COUNT = len(HISTORY["commits"])
BRAIN = next(b for b in PROJECT["brains"] if b["selected"])
KEY = TRUST["keys"][0]
SIG = AUTH["signatures"][0]
HANDLE = "afiorenza"
PULL = f"vitruvio dist pull empireo.studio/{HANDLE}/{PROJECT['name']}-{BRAIN['name']} --tag {TAGS['entries'][0]['tag']}"

MODULES = [
    ("canonical", "Lo observado: las fuentes, byte a byte."),
    ("episodic", "Lo que ocurrió, en contexto. Solo se agrega."),
    ("semantic", "Lo consolidado: conceptos, hechos, relaciones."),
    ("procedural", "Cómo se hace una tarea, paso a paso."),
    ("provenance", "De dónde salió cada bloque y qué fue de él."),
]
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def e(text: object) -> str:
    return html.escape(str(text))


def bare(digest: str) -> str:
    return digest.split(":", 1)[1] if ":" in digest else digest


def when(iso: str) -> str:
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}, {d:%H:%M} UTC"


def digest(value: str, n: int = 12, strong: bool = False) -> str:
    short = bare(value)[:n]
    inner = f"<b>{short}</b>…" if strong else f"{short}…"
    return f'<span class="digest" title="{e(value)}">{inner}</span>'


def index_of(module: dict) -> str:
    model = module.get("embedding_model")
    return "ninguno" if not model else "vector · " + model.split("@", 1)[0]


ICONS = {
    "card": '<rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="M3.5 10h17M7 14.5h4"/>',
    "user": '<circle cx="12" cy="8.5" r="4"/><path d="M4.5 20c.8-3.8 3.7-6 7.5-6s6.7 2.2 7.5 6"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
    "down": '<path d="m6 9 6 6 6-6"/>',
    "right": '<path d="m9 6 6 6-6 6"/>',
    "history": '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3.5 8.5"/><path d="M3.5 3.5v5h5M12 7.5V12l3 2"/>',
    "shield": '<path d="M12 3.5 19.5 6v6c0 4.6-3.2 7.6-7.5 8.5C7.700 19.6 4.5 16.6 4.5 12V6z"/>',
    "tag": '<path d="M3.5 12.5v-9h9L21 12l-9 9z"/><circle cx="8" cy="8" r="1.3"/>',
    "layers": '<path d="m12 3.5 9 4.7-9 4.700-9-4.700z"/><path d="m3 13 9 4.700 9-4.700"/>',
    "book": '<path d="M5 4.500h13.5v15H6.500A1.500 1.500 0 0 1 5 18z"/><path d="M5 18a1.500 1.500 0 0 1 1.500-1.500h12"/>',
    "grid": '<rect x="4" y="4" width="6.500" height="6.500" rx="1"/><rect x="13.500" y="4" width="6.500" height="6.500" rx="1"/><rect x="4" y="13.500" width="6.500" height="6.500" rx="1"/><rect x="13.500" y="13.500" width="6.500" height="6.500" rx="1"/>',
    "merge": '<circle cx="6.500" cy="6" r="2.300"/><circle cx="6.500" cy="18" r="2.300"/><circle cx="17.500" cy="12" r="2.300"/><path d="M6.500 8.300v7.400M6.500 9c0 2.500 3 3 8.700 3"/>',
    "sliders": '<path d="M4 7h9m5 0h2M4 12h3m5 0h8M4 17h11m5 0h0"/><circle cx="15.500" cy="7" r="2"/><circle cx="9.500" cy="12" r="2"/><circle cx="17.500" cy="17" r="2"/>',
    "download": '<path d="M12 4v11m-4.500-4.500L12 15l4.500-4.500M5 19.500h14"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="9.5" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
    "left": '<path d="m15 6-6 6 6 6"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "doc": '<path d="M7 3.5h7l4 4v13H7z"/><path d="M14 3.5v4h4M9.5 12.5h6M9.5 16h6"/>',
    "key": '<circle cx="8" cy="15" r="3.5"/><path d="m10.5 12.5 8-8m-3 3 2.5 2.5"/>',
    "arrow": '<path d="M5 12h14m-5-5 5 5-5 5"/>',
    "github": '<path d="M9 19c-4 1.300-4-2-5.500-2.500M15 21v-3.500c0-1 .1-1.400-.5-2 2.800-.3 5.500-1.400 5.500-6a4.600 4.600 0 0 0-1.300-3.200 4.200 4.200 0 0 0-.1-3.200s-1.100-.3-3.500 1.300a12 12 0 0 0-6.200 0C6.500 2.800 5.400 3.100 5.400 3.100a4.200 4.200 0 0 0-.1 3.200A4.600 4.600 0 0 0 4 9.500c0 4.600 2.700 5.700 5.500 6-.6.6-.6 1.200-.5 2V21"/>',
}


def icon(name: str, size: int = 16) -> str:
    return (
        f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>'
    )


def svg_file(name: str, cls: str) -> str:
    raw = (LOGO / name).read_text()
    raw = raw[raw.index("<svg") :]
    return raw.replace("<svg", f'<svg class="{cls}"', 1)


LOCKUP = svg_file("lockup-h-s-on-pitch.svg", "lockup")
MARK = svg_file("mark-m-on-pitch.svg", "mark")

TABS = [
    ("Overview", "book", None, True),
    ("Modules", "layers", HEAD["block_count"], False),
    ("Catalog", "grid", None, False),
    ("History", "history", SNAPSHOT_COUNT, False),
    ("Trust", "shield", None, False),
    ("Proposals", "merge", 1, False),
    ("Settings", "sliders", None, False),
]


def chip(text: str, kind: str = "", with_icon: str | None = None) -> str:
    return f'<span class="chip {kind}">{icon(with_icon, 13) if with_icon else ""}{e(text)}</span>'


def tabs(style: str, current: str = "Overview", counts: bool = True) -> str:
    items = []
    for label, ic, count, _ in TABS:
        cur = ' aria-current="page"' if label == current else ""
        badge = f'<span class="count">{count}</span>' if count is not None and counts else ""
        lead = icon(ic, 15) if style == "line" else ""
        items.append(f'<a href="#"{cur}>{lead}{label}{badge}</a>')
    return f'<nav class="tabs {style}" aria-label="brain"><div class="in">{"".join(items)}</div></nav>'


def topbar(crumbs: bool, mobile: bool, query: str = "", scope: str | None = None) -> str:
    trail = ""
    if crumbs and not mobile:
        trail = (
            f'<nav class="crumbs" aria-label="breadcrumb"><a href="#">{HANDLE}</a><span class="sep">/</span>'
            f'<a href="#">{e(PROJECT["name"])}</a><span class="sep">/</span><b>{e(BRAIN["name"])}</b>{tag_select()}</nav>'
        )
    search = (
        f'<button class="iconbtn" type="button" aria-label="Buscar">{icon("search", 18)}</button>'
        if mobile
        else f'<label class="search">{icon("search", 15)}<input type="search" placeholder="Buscar en {e(scope or BRAIN["name"])}" value="{e(query)}" aria-label="Buscar"><kbd>/</kbd></label>'
    )
    lang = "" if mobile else '<a class="lang" href="#" lang="en">English</a>'
    return (
        f'<header class="top"><a class="wordmark" href="#" aria-label="Empireo">{LOCKUP}</a>{trail}'
        f'<span class="spacer"></span>{search}{lang}<a class="avatar" href="#" aria-label="Cuenta">A</a></header>'
    )


def tag_select() -> str:
    first = TAGS["entries"][0]
    return f'<button class="sel" type="button">{icon("tag", 13)}<span>{e(first["tag"])} · {e(first["branch"])}</span>{icon("down", 13)}</button>'


def stamps() -> str:
    why_auth = f"firmado sobre el head por una clave que el trust root autoriza para este cambio: {e(SIG['subject'])} ({', '.join(SIG['claimed_scopes'])})"
    return (
        '<div class="stamps">'
        '<div class="stamp ok"><span class="k">Integrity</span><span class="seal" title="integrity: true">intacto</span>'
        '<p class="why">cada bloque hashea a su id y cada módulo recalcula a su root</p></div>'
        f'<div class="stamp ok"><span class="k">Authenticity</span><span class="seal" title="state: {e(AUTH["state"])}">{e(AUTH["state"])}</span>'
        f'<p class="why">{why_auth}</p></div></div>'
    )


def modules_table(swatches: bool) -> str:
    rows = []
    for name, detail in MODULES:
        m = HEAD["modules"][name]
        sw = f'<i class="sw {name}"></i>' if swatches else ""
        rows.append(
            f'<tr><td class="t">{sw}<a href="#">{name}</a><span class="detail">{detail}</span></td>'
            f'<td class="num" data-label="bloques">{m["block_count"]}</td>'
            f'<td class="root">{digest(m["root"])}</td><td class="idx">{index_of(m)}</td></tr>'
        )
    return (
        '<table class="tbl"><thead><tr><th>Módulo</th><th class="num">bloques</th><th class="root">Merkle root</th>'
        f'<th class="idx">Índice viajero</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
    )


def commit_rows(rail: bool) -> str:
    out = []
    for i, s in enumerate(HISTORY["snapshots"][:3]):
        state = s["authenticity"]
        kind = "ok" if state == "authorized" else "warn" if state in ("unsigned", "attributable") else "bad"
        who = s["actors"][0]["id"]
        dot = f'<i class="dot{" head" if i == 0 else ""}"></i>' if rail else ""
        out.append(
            f'<li>{dot}<a class="digest" href="#" title="{e(s["digest"])}"><b>{bare(s["digest"])[:8]}</b></a>'
            f'{chip(state, kind)}<span class="who">{e(who)}</span><time>{when(s["created_at"])}</time></li>'
        )
    return f'<ul class="commits{" rail" if rail else ""}">{"".join(out)}</ul>'


def trust_section() -> str:
    scopes = " ".join(chip(s) for s in KEY["scopes"])
    return (
        '<section><h2>Trust root</h2><dl>'
        f'<dt>digest</dt><dd>{digest(TRUST["trust_root"]["digest"])}</dd>'
        f'<dt>revisión</dt><dd>{TRUST["trust_root"]["revision"]} · govern quorum {TRUST["trust_root"]["govern_quorum"]}</dd>'
        f'<dt>firmado por</dt><dd><span class="handle">@{HANDLE}</span> <span class="muted">{e(KEY["subject"])}</span><br>'
        f'<span class="digest" title="{e(KEY["fingerprint"])}">{e(KEY["fingerprint"][:19])}…</span></dd>'
        f'<dt>scopes</dt><dd class="chips">{scopes}</dd></dl>'
        f'<a class="more" href="#">Trust {icon("right", 13)}</a></section>'
    )


def tags_section() -> str:
    items = "".join(
        f'<li><span class="mono">{e(t["tag"])}</span><span class="muted">{" · ".join(x for x in (t["kind"], t["branch"]) if x)}</span></li>'
        for t in TAGS["entries"]
    )
    return f'<section><h2>Tags y branches</h2><ul class="tags">{items}</ul></section>'


def install_row() -> str:
    return (
        f'<div class="cmd"><code>{e(PULL)}</code>'
        f'<button class="btn sm" type="button" data-copy="{e(PULL)}" data-copied="Copiado">{icon("copy", 13)}<span>Copiar</span></button></div>'
    )


def composition() -> str:
    total = HEAD["block_count"]
    segs = "".join(
        f'<i class="{name}" style="flex:{HEAD["modules"][name]["block_count"]}" title="{name}: {HEAD["modules"][name]["block_count"]}"></i>'
        for name, _ in MODULES
    )
    legend = "".join(
        f'<li><i class="sw {name}"></i><span>{name}</span><span class="num">{HEAD["modules"][name]["block_count"] / total:.1%}</span></li>'
        for name, _ in MODULES
    )
    return f'<section><h2>Composición</h2><div class="bar" role="img" aria-label="Bloques por módulo">{segs}</div><ul class="legend">{legend}</ul></section>'


def head_facts() -> str:
    return f'{when(HEAD["created_at"])} · {HEAD["block_count"]} bloques · {len(HEAD["parents"])} parent'


def screen_a(mobile: bool) -> str:
    """Direction A: the polished folio. Margin, text, gloss; the margin carries the edition, not a running head."""
    size = "m" if mobile else "d"
    edition = (
        '<div class="edition"><span class="k">Snapshot head</span>'
        f'{digest(HEAD["digest"], 16, strong=True)}<span class="muted">{when(HEAD["created_at"])}</span>'
        f'<span class="muted">{HEAD["block_count"]} bloques · {len(HEAD["parents"])} parent</span></div>'
    )
    crumbline = (
        f'<div class="crumbline"><span class="path"><a href="#">{HANDLE}</a><span class="sep">/</span><a href="#">{e(PROJECT["name"])}</a></span>{tag_select()}</div>'
        if mobile
        else ""
    )
    return (
        f'<article class="screen A {size}" data-name="A · Folio · {"390" if mobile else "1440"}">'
        f'{topbar(crumbs=True, mobile=mobile)}{crumbline}{tabs("block")}'
        '<main class="folio">'
        f'<aside class="margin"><div class="plate">{MARK}</div>{edition}</aside>'
        '<div class="text">'
        f'<div class="title"><h1>{e(BRAIN["name"])}</h1>{chip("público", with_icon="globe")}</div>'
        f'<p class="read">{e(BRAIN["description"])}</p>'
        f'{stamps()}{modules_table(swatches=False)}</div>'
        f'<aside class="gloss">{trust_section()}'
        f'<section><h2>Últimos snapshots</h2>{commit_rows(rail=False)}<a class="more" href="#">Toda la historia · {SNAPSHOT_COUNT} {icon("right", 13)}</a></section>'
        f'{tags_section()}<section><h2>Instalar este brain</h2>{install_row()}</section></aside>'
        "</main></article>"
    )


def install_action(pull: str = PULL) -> str:
    return (
        f'<details class="install"><summary class="btn">{icon("download", 15)}<span>Instalar</span>{icon("down", 13)}</summary>'
        '<div class="pop"><p>Traé este brain a tu máquina con la CLI de vitruvio.</p>'
        f'<div class="cmd"><code>{e(pull)}</code><button class="btn sm" type="button" data-copy="{e(pull)}" data-copied="Copiado">'
        f'{icon("copy", 13)}<span>Copiar</span></button></div></div></details>'
    )


def brainhead(mobile: bool, current: str, name: str | None = None, public: bool = True, lead: str | None = None, published: bool = True) -> str:
    """The forge's brain header: path, name, visibility, actions, then the line tabs."""
    name = name or BRAIN["name"]
    lead = BRAIN["description"] if lead is None else lead
    vis = chip("público", with_icon="globe") if public else chip("privado", with_icon="lock")
    actions = f'<div class="actions">{"" if mobile else tag_select()}{install_action()}</div>' if published else ""
    return (
        f'<div class="brainhead{"" if current == "Overview" else " compact"}"><div class="in">'
        f'<div class="idline"><span class="path"><a href="#">{HANDLE}</a><span class="sep">/</span><a href="#">{e(PROJECT["name"])}</a><span class="sep">/</span></span>'
        f'<h1>{e(name)}</h1>{vis}{actions}</div>'
        f'<p class="lead">{e(lead)}</p>{tag_select() if mobile and published else ""}</div>{tabs("line", current, counts=published)}</div>'
    )


def shell_b(mobile: bool, label: str, current: str, content: str, rail: str = "", layout: str = "", query: str = "", **head: object) -> str:
    """One forge screen: top bar, brain header, tabs, a content column and an optional metadata rail."""
    size = "m" if mobile else "d"
    aside = f'<aside class="rail">{rail}</aside>' if rail else ""
    return (
        f'<article class="screen B {size}" data-name="{e(label)} · {"390" if mobile else "1440"}">'
        f'{topbar(crumbs=False, mobile=mobile, query=query)}{brainhead(mobile, current, **head)}'
        f'<main class="forge {layout}{"" if rail else " norail"}"><div class="content">{content}</div>{aside}</main></article>'
    )


def overview_parts() -> tuple[str, str]:
    signer = HEAD["actors"][0]["id"].split("@")[0]
    headbar = (
        '<section class="headbar" aria-label="Snapshot head">'
        f'<div class="who"><span class="avatar sm">A</span><b>{signer}</b>'
        f'{digest(HEAD["digest"], 16, strong=True)}{chip("head")}<span class="muted facts">{head_facts()}</span>'
        f'<a class="count" href="#">{icon("history", 14)}{SNAPSHOT_COUNT} snapshots</a></div>{stamps()}</section>'
    )
    about = (
        f'<section><h2>Acerca de</h2><p class="read">{e(BRAIN["description"])}</p><dl>'
        f'<dt>proyecto</dt><dd><a href="#">{HANDLE}/{e(PROJECT["name"])}</a></dd>'
        f'<dt>bloques</dt><dd class="mono">{HEAD["block_count"]}</dd>'
        f'<dt>snapshots</dt><dd class="mono">{SNAPSHOT_COUNT}</dd></dl></section>'
    )
    content = (
        f'{headbar}<section class="box"><header><b>5 módulos</b><span class="muted">{HEAD["block_count"]} bloques en el head</span></header>{modules_table(swatches=True)}</section>'
        f'<section class="activity"><header><h2>Actividad</h2><a class="more" href="#">Toda la historia · {SNAPSHOT_COUNT} {icon("right", 13)}</a></header>{commit_rows(rail=True)}</section>'
    )
    return content, f"{about}{trust_section()}{tags_section()}{composition()}"


def screen_b(mobile: bool) -> str:
    """Direction B: the forge. A brain header with its actions, line tabs, a content column and a metadata rail."""
    content, rail = overview_parts()
    return shell_b(mobile, "B · Forge", "Overview", content, rail)


MAP = [
    ("Repositorio", "Brain", "una unidad publicable de conocimiento, con sus cinco módulos"),
    ("README", "Overview", "descripción, head y los dos veredictos; no hay un archivo que renderizar"),
    ("Árbol de archivos", "Modules → blocks", "se navega por tipo de memoria, no por carpetas"),
    ("Commit", "Snapshot", "encadenado por hash; el head es el que se instala"),
    ("Blame", "Provenance", "de dónde salió cada block y qué evidencia cita"),
    ("Pull request", "Proposal", "un snapshot ofrecido desde otro brain; se revisa acá y se mergea con la CLI"),
    ("Tags y releases", "Tags", "latest por defecto; los demás son releases"),
    ("Botón Code", "Instalar", "el comando de pull, a un clic y fuera del camino"),
    ('Check verde "Verified"', "Integrity + Authenticity", "dos sellos, cada uno con su razón; nunca una sola insignia"),
    ("Sin equivalente", "Catalog y Trust", "los ejes del conocimiento, y el trust root con sus claves y scopes"),
]
NAMES = [
    ("LUNA", "Projects"), ("FIRENZE", "Project"), ("VENERE", "New project"), ("EMPIREO", "Overview"),
    ("STELLE FISSE", "Module"), ("SATURNO", "Block"), ("SOLE", "Catalog"), ("MARTE", "Search"),
    ("PRIMO MOBILE", "History"), ("GIOVE", "Trust"), ("MERCURIO", "Proposals"), ("EDEN", "Brain settings"),
    ("LA PORTA", "Onboarding"), ("RAVENNA", "Account settings"), ("SELVA", "Página no encontrada"),
    ("DITE", "No se pudo leer la página"), ("STIGIA", "No se pudo leer el brain"),
]

CSS = (HERE / "overview.css").read_text()
JS = """
for (const b of document.querySelectorAll('[data-copy]')) {
  b.addEventListener('click', async () => {
    const label = b.querySelector('span'); const was = label.textContent;
    try { await navigator.clipboard.writeText(b.dataset.copy); label.textContent = b.dataset.copied; } catch (err) {}
    setTimeout(() => { label.textContent = was; }, 1400);
  });
}
"""


def page() -> str:
    rows = "".join(f"<tr><td>{a}</td><td><b>{b}</b></td><td>{c}</td></tr>" for a, b, c in MAP)
    names = "".join(f"<li><s>{old}</s><span>{new}</span></li>" for old, new in NAMES)
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Empireo · v2 · overview en dos direcciones</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Alegreya:ital,wght@0,400;0,500;0,700;1,400;1,500&family=Alegreya+SC:wght@400;500;700&family=Alegreya+Sans:ital,wght@0,400;0,500;0,700;1,400&family=Chivo+Mono:wght@400;500&display=swap">
<style>{CSS}</style></head>
<body>
<div class="doc">
  <h1>El overview de un brain, dibujado de dos maneras</h1>
  <p class="lede">Mismos datos (el brain <code>simulacion</code> real), misma paleta y misma tipografía: lo único que cambia es la estructura. Elegí una y el resto de las pantallas la sigue.</p>
  <div class="notes">
    <div><h2>A · Folio</h2><p>Margen, texto, glosa. El margen deja de nombrar esferas y pasa a decir qué edición estás leyendo: el snapshot head. Los veredictos y los módulos quedan en el centro; trust root, historia y tags, en letra más chica al costado.</p><p class="muted">A favor: identidad propia, lectura tranquila. En contra: hay que aprender dónde está cada cosa; las acciones no tienen un lugar obvio.</p></div>
    <div><h2>B · Forge</h2><p>Cabecera de brain con sus acciones, tabs con íconos y contadores, columna de contenido y riel de metadatos. Quien usó GitHub ya sabe moverse. Los dos veredictos viven dentro de la barra del head, donde un forge pondría el último commit.</p><p class="muted">A favor: se entiende en segundos, escala a más acciones. En contra: se parece más a lo conocido; la identidad queda en color, tipografía y sellos.</p></div>
  </div>
  <h2 class="sec">De GitHub a Empireo</h2>
  <table class="map"><thead><tr><th>En un forge de código</th><th>En Empireo</th><th>Qué cambia</th></tr></thead><tbody>{rows}</tbody></table>
  <h2 class="sec">Nombres de superficie, sin la Comedia</h2>
  <ul class="names">{names}</ul>
</div>
<div class="set"><h2>A · Folio</h2><div class="canvas">{screen_a(False)}{screen_a(True)}</div></div>
<div class="set"><h2>B · Forge</h2><div class="canvas">{screen_b(False)}{screen_b(True)}</div></div>
<script>{JS}</script>
</body></html>
"""


if __name__ == "__main__":
    out = HERE / "overview.html"
    out.write_text(page())
    print(f"wrote {out} ({out.stat().st_size} bytes)")
