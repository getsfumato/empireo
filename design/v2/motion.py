"""Phase 7: how empireo moves. Tokens, the moments that move, loaders, and the shader of the landing.

Every specimen is the real component from the screens, played by the styles in motion.css; "Repetir" plays it
again. Run `python3 motion.py` (after `python3 -I art.py`). In code the timings are the same custom properties.
"""

import json
import re

import brand
import build as b
import components as c
import landing
import more
import plate
import screens as s
from build import e, icon

REPLAY = '<button class="btn sm ghost" type="button" data-replay>Repetir</button>'

DURATIONS = [
    ("--dur-press", "80ms", "La respuesta a un clic: el botón cede."),
    ("--dur-fast", "120ms", "Hover y cambios de color."),
    ("--dur", "180ms", "Un control cambia de estado. Todo lo que se va."),
    ("--dur-slow", "280ms", "Entra una capa: popover, menú, toast. El indicador de tab."),
    ("--dur-page", "360ms", "Entra contenido: una página, una lista."),
    ("--dur-mark", "520ms", "Lo que se dice una sola vez: el sello de un veredicto."),
]
CURVES = [
    ("--ease-out", "cubic-bezier(.16, 1, .3, 1)", "Entrar y responder: arranca rápido y frena."),
    ("--ease-in", "cubic-bezier(.7, 0, .84, 0)", "Salir: arranca lento y se va."),
    ("--ease-move", "cubic-bezier(.65, 0, .35, 1)", "Ir de un lugar a otro dentro de la pantalla: el loader."),
]
# what moves, when, and with which tokens: the handoff table
INVENTORY = [
    ("Hover de botón, fila o tab", "al pasar", "--dur-fast · --ease-out", "color y fondo"),
    ("Presionar un botón", "al apretar", "--dur-press", "escala a .97"),
    ("Indicador de tab", "al cambiar de tab", "--dur-slow · --ease-out", "se desliza y cambia de ancho"),
    ("Cambio de página", "al navegar dentro de un brain", "--dur-page · --ease-out", "solo el contenido: sube 8 px y aparece; la cabecera queda quieta"),
    ("Entrada de lista", "al llegar los datos", "--dur-page · --stagger", "cada fila 40 ms después de la anterior, hasta ocho"),
    ("Popover y menú", "al abrir / al cerrar", "--dur-slow · --dur", "se despliega desde su borde; se va más rápido"),
    ("Toast", "al terminar algo fuera de vista", "--dur-slow · --dur", "sube 12 px; se queda 3,5 s; se va hacia abajo"),
    ("Copiado", "al copiar", "--dur · --ease-out", "el ícono pasa a tilde en el mismo botón; vuelve solo a los 1,4 s"),
    ("Sello de veredicto", "al terminar de verificar", "--dur-mark", "el sello cae y se asienta; el motivo aparece después; 160 ms entre sellos"),
    ("Digest", "al calcularse", "420 ms", "los caracteres se fijan de izquierda a derecha"),
    ("Riel de history", "al abrir History", "--dur-slow · 70 ms por tramo", "la línea se dibuja hacia abajo y cada snapshot llega con su tramo"),
    ("Esqueleto", "si los datos tardan más de 300 ms", "1,6 s, lineal", "barrido; el contenido lo reemplaza sin mover nada"),
    ("Loader de órbitas", "instalando, o un botón ocupado", "2,4 / 4 / 6,4 s por anillo", "gira mientras dura; el más interno, el más rápido"),
    ("Lámina", "landing y sign-in", "150 a 640 s por banda", "gira siempre, casi imperceptible; se detiene fuera de pantalla"),
]


def comp(name: str, rule: str, body: str, cls: str = "wide", replay: bool = True) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (
        f'<article class="comp" id="m-{slug}"><header><h3>{e(name)}</h3><p class="rule">{rule}</p>{REPLAY if replay else ""}</header>'
        f'<div class="specs {cls}">{body}</div></article>'
    )


def demo(html: str, cls: str = "") -> str:
    return f'<div class="demo {cls}">{html}</div>'


def tokens() -> str:
    rows = "".join(
        f'<code>{name}</code><span class="muted">{value}</span><div class="m-track" style="--d:var({name});--e:var(--ease-out)"><i></i></div>'
        for name, value, _ in DURATIONS
    )
    curves = "".join(
        f'<code>{name}</code><span class="muted">{value}</span><div class="m-track red" style="--d:900ms;--e:var({name})"><i></i></div>'
        for name, value, _ in CURVES
    )
    uses = "".join(f"<tr><th><code>{n}</code></th><td>{v}</td><td>{e(use)}</td></tr>" for n, v, use in DURATIONS + CURVES)
    uses += "<tr><th><code>--stagger</code></th><td>40ms</td><td>Entre las filas de una lista que entra, para las primeras ocho.</td></tr>"
    uses += "<tr><th><code>--rise</code></th><td>8px</td><td>Cuánto viaja el contenido que entra.</td></tr>"
    table = f'<table class="m-table"><thead><tr><th>Token</th><th>Valor</th><th>Para qué</th></tr></thead><tbody>{uses}</tbody></table>'
    return c.group(
        "tokens", "Tokens",
        "Seis duraciones y tres curvas. Lo que entra usa --ease-out; lo que se va usa --ease-in y tarda menos de lo que tardó en llegar.",
        comp("Duraciones", "Un punto cruza la pista en cada duración. Las tres primeras casi no se ven: son respuestas, no animaciones.", c.spec("duraciones, con --ease-out", demo(f'<div class="m-tracks">{rows}</div>')))
        + comp("Curvas", "La misma distancia en 900 ms con cada curva, para ver la diferencia.", c.spec("curvas, a 900 ms", demo(f'<div class="m-tracks">{curves}</div>')))
        + comp("Tabla", "Los mismos nombres van a <code>globals.css</code>.", c.spec("tokens", table), replay=False),
    )


def copy_button(text: str) -> str:
    return (
        f'<div class="cmd pre"><code>{e(text)}</code><button class="btn sm m-copy" type="button" data-m-copy="{e(text)}">'
        f'<span class="ics">{icon("copy", 13)}{icon("check", 13)}</span><span class="lb">Copiar</span></button></div>'
    )


def moments() -> str:
    notes = {title: note for _, title, note, _ in s.sets() if title in ("Overview", "Modules", "Catalog", "History", "Trust", "Proposals")}
    notes["Settings"] = "Descripción, visibilidad y tag por defecto."
    tabs = b.tabs("line").replace('class="tabs', 'class="tabs m-tabs').replace('</div></nav>', '<i class="ind"></i></div></nav>')
    paging = (
        f'<div class="B" data-notes="{e(json.dumps(notes, ensure_ascii=False))}">{tabs}'
        f'<div class="m-panel in"><h2 class="title">Overview</h2><p class="read">{e(notes["Overview"])}</p></div></div>'
    )
    touch = (
        '<div class="m-touch"><button class="btn primary" type="button">Crear una cuenta</button><button class="btn" type="button">Tus proyectos</button>'
        f'<button class="btn ghost" type="button">{icon("history", 15)}<span>Reintentar</span></button></div>'
    )
    results = "<ol class=\"results\">" + c.cut(s.search()[0], "<li>", "</li>", 3) + "</ol>"
    rail = re.search(r'<ul class="commits rail".*?</ul>', "".join(b.overview_parts()), re.S).group(0)
    stamps = f'<div class="B m-head"><section class="headbar">{b.stamps()}</section></div>'
    loading = s.loading()[0]
    sk = loading[loading.index('<div class="stamps">') : loading.index("</section>")]
    install = (
        f'<div class="B m-head"><section class="headbar m-swap"><div class="m-sk" aria-hidden="true">{sk}</div><div class="m-real">{b.stamps()}</div></section>'
        f'<p class="installing">{brand.orbit(26)}Instalando el head para leerlo en profundidad…</p></div>'
    )
    digest = b.bare(s.BLOCK_ID)[:24]
    toast = (
        '<button class="btn" type="button" data-replay>Guardar cambios</button>'
        f'<div class="toaster"><div class="toast" role="status">{icon("check", 16)}<b>Guardado.</b></div></div>'
    )
    return c.group(
        "momentos", "Lo que se mueve",
        "Cada momento con el componente real. Se reproduce al entrar en pantalla; «Repetir» lo vuelve a pasar.",
        comp("Hover y presionar", "Pasá el mouse y apretá. El color cambia en 120 ms; al apretar, el botón cede a .97 en 80 ms.", c.spec("en vivo", touch), replay=False)
        + comp("Tabs y cambio de página", "Tocá una tab. El indicador se desliza; debajo cambia solo el contenido, que sube 8 px. La cabecera del brain no se mueve.", c.spec("en vivo", paging), replay=False)
        + comp("Entrada de lista", "Las filas llegan de arriba hacia abajo, 40 ms entre una y otra. A partir de la octava entran juntas.", c.spec("brains de un proyecto", demo(more.brain_rows())) + c.spec("resultados de búsqueda", demo(results)))
        + comp("Sello de veredicto", "El sello cae sobre la página y se asienta; recién después se lee el motivo. Integrity primero, Authenticity 160 ms después: son dos, nunca uno.", c.spec("al terminar de verificar", demo(stamps)))
        + comp("Instalación", "Mientras se instala, el esqueleto guarda el lugar y el loader dice qué pasa. Al terminar, los sellos toman ese mismo lugar: nada salta.", c.spec("de instalando a verificado", demo(install, "m-install")))
        + comp("Riel de history", "La línea se dibuja hacia abajo y cada snapshot aparece con su tramo.", c.spec("al abrir History", demo(f'<div class="B d">{rail}</div>')))
        + comp("Digest", "Al calcularse, los caracteres se fijan de izquierda a derecha en 420 ms. El ancho no cambia: es monoespaciada.", c.spec("al calcularse", demo(f'<span class="digest" data-scramble="{digest}">{digest}</span>')))
        + comp("Copiado", "Tocá «Copiar». El botón confirma en su lugar y vuelve solo. No dispara un toast.", c.spec("en vivo", copy_button(b.PULL)), replay=False)
        + comp("Toast", "Entra desde abajo en 280 ms, se queda 3,5 s y se va en 180 ms. Solo para lo que terminó fuera de la vista.", c.spec("al guardar", demo(toast, "m-toast"))),
    )


def loaders() -> str:
    orbits = "".join(f"<span>{brand.orbit(n)}{label}</span>" for n, label in ((64, "64 · página"), (26, "26 · en línea"), (16, "16 · botón")))
    busy = f"<span>{c.button('Guardando…', 'primary', busy=True)}botón ocupado</span>"
    skeleton = c.cut(s.loading()[0], '<section class="box"', "</section>")
    rule = (
        "<tr><th>Menos de 300 ms</th><td>Nada. Un loader que aparece y desaparece molesta más que la espera.</td></tr>"
        "<tr><th>De 300 ms a 1 s</th><td>El loader de órbitas chico, en el lugar donde se pidió: el botón, la línea.</td></tr>"
        "<tr><th>Más de 1 s, con forma conocida</th><td>Esqueleto de esa superficie, con barrido.</td></tr>"
        "<tr><th>Instalar un head</th><td>Loader de órbitas y una frase que dice qué se está haciendo. Sin porcentaje: la API no informa avance.</td></tr>"
    )
    return c.group(
        "loaders", "Loaders",
        "Un solo loader de marca, en tres tamaños, y esqueletos por superficie. Cuál va depende de cuánto se espera.",
        comp("Órbitas", "El logo abierto: el punto rojo al centro y los demás girando. Tres dibujos según el tamaño, para que las órbitas se vean siempre.", c.spec("tamaños", f'<div class="m-loaders">{orbits}{busy}</div>'), replay=False)
        + comp("Esqueleto", "Tiene la forma de lo que viene y ocupa su lugar exacto.", c.spec("tabla de módulos", f'<div class="B">{skeleton}</div>'), replay=False)
        + comp("Cuál usar", "La regla es el tiempo de espera, no el tipo de pantalla.", c.spec("regla", f'<table class="m-table"><tbody>{rule}</tbody></table>'), replay=False),
    )


def inventory() -> str:
    rows = "".join(f"<tr><th>{e(a)}</th><td>{e(w)}</td><td><code>{e(t)}</code></td><td>{e(h)}</td></tr>" for a, w, t, h in INVENTORY)
    table = f'<table class="m-table"><thead><tr><th>Qué</th><th>Cuándo</th><th>Tiempo</th><th>Cómo</th></tr></thead><tbody>{rows}</tbody></table>'
    return c.group("inventario", "Inventario", "Todo lo que se mueve en la app, en una tabla. Lo que no está acá, no se anima.", comp("Tabla", "Es la lista para el código.", c.spec("inventario", table), replay=False))


def shader() -> str:
    hero = landing.nav() + landing.hero()
    frames = landing.frame(False, "Hero con shader", hero) + landing.frame(True, "Hero con shader", hero)
    note = (
        "El hero de la landing dibujado por un fragment shader: las mismas bandas girando, la tinta iluminada por una luz que sigue al cursor, "
        "una onda lenta que sale del centro y chispas que se alejan. Movés el mouse sobre el grabado para verlo. Sin WebGL o con movimiento reducido queda la lámina en CSS."
    )
    return f'<div class="set" id="shader"><h2>Shader de la landing</h2><p class="muted">{note}</p><div class="canvas">{frames}</div></div>'


JS = r"""
const params = new URLSearchParams(location.search);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const HEX = '0123456789abcdef';
const scramble = (el) => {
  const full = el.dataset.scramble, t0 = performance.now(), total = 420;
  if (calm) { el.textContent = full; return; }
  const step = (now) => {
    const k = Math.min(1, (now - t0) / total), fixed = Math.floor(k * full.length);
    el.textContent = full.slice(0, fixed) + [...full.slice(fixed)].map(() => HEX[Math.floor(Math.random() * 16)]).join('');
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
};
const play = (d) => {
  d.classList.remove('play'); void d.offsetWidth; d.classList.add('play');
  for (const el of d.querySelectorAll('[data-scramble]')) scramble(el);
};
for (const rail of document.querySelectorAll('.demo .commits.rail')) [...rail.children].forEach((li, n) => li.style.setProperty('--n', n));
const demos = [...document.querySelectorAll('.demo')];
if (params.has('t')) demos.forEach((d) => d.classList.add('play'));
else {
  const first = new IntersectionObserver((entries) => { for (const en of entries) if (en.isIntersecting) { first.unobserve(en.target); play(en.target); } }, {threshold: .6});
  demos.forEach((d) => first.observe(d));
}
document.addEventListener('click', (ev) => {
  const again = ev.target.closest('[data-replay]');
  if (again) for (const d of again.closest('.comp').querySelectorAll('.demo')) play(d);
  const copy = ev.target.closest('[data-m-copy]');
  if (copy && !copy.classList.contains('done')) {
    const label = copy.querySelector('.lb'), was = label.textContent;
    navigator.clipboard?.writeText(copy.dataset.mCopy).catch(() => {});
    copy.classList.add('done'); label.textContent = 'Copiado';
    setTimeout(() => { copy.classList.remove('done'); label.textContent = was; }, 1400);
  }
});
for (const nav of document.querySelectorAll('.m-tabs')) {
  const strip = nav.querySelector('.in'), ind = nav.querySelector('.ind'), host = nav.closest('[data-notes]'), panel = host.querySelector('.m-panel');
  const notes = JSON.parse(host.dataset.notes);
  const name = (a) => [...a.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
  const place = () => { const cur = strip.querySelector('[aria-current]'); ind.style.setProperty('--x', cur.offsetLeft + 'px'); ind.style.setProperty('--w', cur.offsetWidth); };
  strip.addEventListener('click', (ev) => {
    const a = ev.target.closest('a'); if (!a) return;
    ev.preventDefault();
    if (a.hasAttribute('aria-current')) return;
    strip.querySelector('[aria-current]').removeAttribute('aria-current'); a.setAttribute('aria-current', 'page'); place();
    panel.querySelector('h2').textContent = name(a); panel.querySelector('p').textContent = notes[name(a)] || '';
    panel.classList.remove('in'); void panel.offsetWidth; panel.classList.add('in');
  });
  document.fonts.ready.then(place); place();
}
"""


def page() -> str:
    b.LOCKUP, b.MARK = brand.lockup(), brand.inline(64, small=False, cls="mark")
    scoped = (b.HERE / "type.css").read_text().replace(".screen.d ", ":is(.screen.d, .sp) ").replace(".screen ", ":is(.screen, .sp) ")
    names = ("screens.css", "type.css", "brand.css", "ui.css", "components.css", "landing.css", "motion.css")
    css = b.CSS + "".join(scoped if n == "type.css" else (b.HERE / n).read_text() for n in names) + brand.ORBIT_CSS + plate.css()
    groups = [("tokens", "Tokens"), ("momentos", "Lo que se mueve"), ("loaders", "Loaders"), ("shader", "Shader de la landing"), ("inventario", "Inventario")]
    nav = "".join(f'<a href="#{g}">{t}</a>' for g, t in groups)
    body = tokens() + moments() + loaders() + shader() + inventory()
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>empireo · v2 · movimiento</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:ital,wdth,wght@0,62..125,100..900;1,62..125,100..900&family=Chivo+Mono:wght@400;500&display=swap">
<style>{css}</style></head>
<body class="sheet">
<div class="doc">
  <h1>Movimiento</h1>
  <p class="lede">Cómo se mueve empireo: los tiempos, cada momento que se anima, los loaders y el shader de la landing. Todo está armado con los componentes reales y se puede volver a reproducir.</p>
</div>
<nav class="jump" aria-label="Grupos">{nav}</nav>
{body}
<script>{landing.JS}{JS}</script>
</body></html>
"""


if __name__ == "__main__":
    out = b.HERE / "motion.html"
    out.write_text(page())
    print(f"wrote {out} ({out.stat().st_size} bytes)")
