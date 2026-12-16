"""empireo design v2: the mark, "Diez" (chosen 2026-12-16). A tetractys: nine paper points and one red at the apex.

Run `python3 design/v2/brand.py`. It writes the canonical SVG files to `design/v2/brand/` and the brand sheet to
`design/v2/brand.html`. `screens.py` takes its lockup and mark from here.

Geometry, in units of the spacing s between neighbouring points: points sit on an equilateral lattice, radius
r = 0.34 s. Below 24 px the mark drops to six points (r = 0.38 s) so the gaps survive. In a square the triangle is
raised by 0.07 s: its mass sits below the middle of its box, and a centred box looks low.
"""

from __future__ import annotations

import math
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "brand"

PITCH, PAPER, VERMILION = "#131313", "#e7ebe4", "#e52216"
SIN60 = math.sin(math.pi / 3)


def points(rows: int, s: float, cx: float, top: float) -> list[tuple[float, float, int]]:
    return [(cx + (j - i / 2) * s, top + i * s * SIN60, i) for i in range(rows) for j in range(i + 1)]


def geometry(small: bool = False, box: float = 64.0) -> tuple[list[tuple[float, float, int]], float, float]:
    """Points, radius and spacing for a square of side `box`."""
    rows, s, k = (3, box * 21 / 64, 0.38) if small else (4, box * 15 / 64, 0.34)
    top = box / 2 - (rows - 1) * s * SIN60 / 2 - 0.07 * s
    return points(rows, s, box / 2, top), k * s, s


def dots(small: bool = False, box: float = 64.0, body: str = "currentColor", apex: str = "var(--brand)", rows_class: bool = False) -> str:
    pts, r, _ = geometry(small, box)
    out = []
    for x, y, row in pts:
        cls = f' class="r{row}"' if rows_class else ""
        out.append(f'<circle{cls} cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{apex if row == 0 else body}"/>')
    return "".join(out)


def inline(size: int, small: bool | None = None, cls: str = "mk", body: str = "currentColor", apex: str = "var(--brand)", label: str = "") -> str:
    """The mark for inline use in a page; picks the six-point drawing under 24 px unless told otherwise."""
    small = size < 24 if small is None else small
    aria = f'role="img" aria-label="{label}"' if label else 'aria-hidden="true"'
    return f'<svg class="{cls}" viewBox="0 0 64 64" width="{size}" height="{size}" {aria}>{dots(small, body=body, apex=apex)}</svg>'


def lockup(cls: str = "") -> str:
    """Mark and wordmark as live text. The outlined SVG lockup waits for the font file."""
    return f'<span class="lockup-d {cls}">{inline(30, small=False)}<span class="wm">empireo</span></span>'


# Orbit: the red point goes to the centre and each row of the triangle becomes a ring around it (2, 3 and 4 points).
# Angles are where each point of a row lands on its ring, left to right, clockwise from three o'clock.
ORBIT = {
    False: {"radii": (11.2, 19.2, 27.2), "dot": 3.3, "core": 1.25, "angles": ((180, 0), (210, 90, 330), (135, 225, 315, 45))},
    True: {"radii": (14.7, 26.1), "dot": 4.7, "core": 1.0, "angles": ((180, 0), (210, 90, 330))},
}

# Every ring turns the same way and the innermost turns fastest, as the rings around the point do in Paradiso XXVIII.
# A point first shrinks where it stands, then travels: smaller points cross each other without clumping.
ORBIT_CSS = """
.orbit .ring { transform-origin: 32px 32px; }
.orbit .dot { transform: translate(var(--tx), var(--ty)); }
.orbit .track { fill: none; stroke: currentColor; stroke-width: var(--tw, .7); opacity: 0; }
.orbit.sm { --tw: 2; --to: .3; }
.orbit.tiny { --tw: 3.4; --to: .34; }
.orbit .k1 { --period: 2.4s; --turn: 1080deg; }
.orbit .k2 { --period: 4s; --turn: 720deg; }
.orbit .k3 { --period: 6.4s; --turn: 360deg; }
.orbit.loop .dot { animation: diez-unfurl 1.1s cubic-bezier(.65, 0, .35, 1) both; }
.orbit.loop .ring { animation: diez-spin var(--period) linear infinite; }
.orbit.loop .track { animation: diez-track-in 1.1s ease-out both; }
.orbit.cycle .dot { animation: diez-cycle 7s cubic-bezier(.65, 0, .35, 1) infinite; }
.orbit.cycle .ring { animation: diez-turn 7s cubic-bezier(.6, 0, .4, 1) infinite; }
.orbit.cycle .track { animation: diez-track 7s ease-in-out infinite; }
@keyframes diez-unfurl { from { transform: translate(var(--tx), var(--ty)); } 28% { transform: translate(var(--tx), var(--ty)) scale(var(--k)); } to { transform: translate(var(--ox), var(--oy)) scale(var(--k)); } }
@keyframes diez-spin { to { transform: rotate(360deg); } }
@keyframes diez-track-in { from, 40% { opacity: 0; } to { opacity: var(--to, .18); } }
@keyframes diez-cycle { 0%, 8%, 92%, 100% { transform: translate(var(--tx), var(--ty)); } 13%, 87% { transform: translate(var(--tx), var(--ty)) scale(var(--k)); } 26%, 74% { transform: translate(var(--ox), var(--oy)) scale(var(--k)); } }
@keyframes diez-turn { 0%, 12% { transform: rotate(0deg); } 88%, 100% { transform: rotate(var(--turn)); } }
@keyframes diez-track { 0%, 18%, 82%, 100% { opacity: 0; } 30%, 70% { opacity: var(--to, .18); } }
.orbit.tiny .k1 { --period: 1.5s; }
.orbit.tiny .track { opacity: var(--to); animation: none; }
@media (prefers-reduced-motion: reduce) { .orbit .dot, .orbit .ring, .orbit .track { animation: none !important; } }
"""


def orbit_inner(small: bool, body: str = "currentColor", apex: str = "var(--brand)") -> str:
    pts, r, _ = geometry(small)
    spec = ORBIT[small]
    rows: dict[int, list[tuple[float, float]]] = {}
    for x, y, row in pts:
        rows.setdefault(row, []).append((x, y))
    out = [f'<circle class="track" cx="32" cy="32" r="{radius}"/>' for radius in spec["radii"]]
    for row in sorted(rows)[1:]:
        radius, angles = spec["radii"][row - 1], spec["angles"][row - 1]
        ring = []
        for (x, y), a in zip(rows[row], angles):
            ox, oy = 32 + radius * math.cos(math.radians(a)), 32 + radius * math.sin(math.radians(a))
            ring.append(
                f'<circle class="dot" r="{r:.2f}" fill="{body}" style="--tx:{x:.2f}px;--ty:{y:.2f}px;--ox:{ox:.2f}px;--oy:{oy:.2f}px;--k:{spec["dot"] / r:.3f}"/>'
            )
        out.append(f'<g class="ring k{row}">{"".join(ring)}</g>')
    (x, y), = rows[0]
    out.append(f'<circle class="dot core" r="{r:.2f}" fill="{apex}" style="--tx:{x:.2f}px;--ty:{y:.2f}px;--ox:32px;--oy:32px;--k:{spec["core"]}"/>')
    return "".join(out)


TINY = {"radius": 23.0, "dot": 5.6, "core": 7.6}


def orbit_tiny(body: str = "currentColor", apex: str = "var(--brand)") -> str:
    """Under 24 px there is no room for a triangle to open: the point, one ring drawn firmly, two points on it."""
    radius, dot, core = TINY["radius"], TINY["dot"], TINY["core"]
    return (
        f'<circle class="track" cx="32" cy="32" r="{radius}"/>'
        f'<g class="ring k1"><circle cx="{32 - radius}" cy="32" r="{dot}" fill="{body}"/><circle cx="{32 + radius}" cy="32" r="{dot}" fill="{body}"/></g>'
        f'<circle cx="32" cy="32" r="{core}" fill="{apex}"/>'
    )


def orbit(size: int, mode: str = "loop", small: bool | None = None) -> str:
    """The animated mark. `loop` opens once and keeps orbiting (loading); `cycle` opens, turns and closes (a showpiece).
    Three drawings by size: nine points on three rings, five on two under 40 px, and the tiny one under 24 px."""
    small = size < 40 if small is None else small
    if size < 24:
        return f'<svg class="mk orbit loop tiny" viewBox="0 0 64 64" width="{size}" height="{size}" role="img" aria-label="Cargando">{orbit_tiny()}</svg>'
    return f'<svg class="mk orbit {mode}{" sm" if small else ""}" viewBox="0 0 64 64" width="{size}" height="{size}" role="img" aria-label="Cargando">{orbit_inner(small)}</svg>'


def loader_file() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" class="orbit loop" viewBox="0 0 64 64" width="64" height="64">'
        f"<style>{ORBIT_CSS}</style>{orbit_inner(False, body=PAPER, apex=VERMILION)}</svg>\n"
    )


# ——— files ———
def file_svg(inner: str, box: int = 64, bg: str = "") -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {box} {box}" width="{box}" height="{box}">{bg}{inner}</svg>\n'


def app_icon() -> str:
    """macOS-style tile on a 1024 canvas: an 824 square with a 185 radius, the mark at 58 % of the tile."""
    pts, r, _ = geometry(False, 480)
    off = (1024 - 480) / 2
    circles = "".join(
        f'<circle cx="{x + off:.1f}" cy="{y + off:.1f}" r="{r:.1f}" fill="{VERMILION if row == 0 else PAPER}"/>' for x, y, row in pts
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0.35" y2="1"><stop offset="0" stop-color="#2a2c2b"/>'
        f'<stop offset="0.7" stop-color="{PITCH}"/></linearGradient></defs>'
        '<rect x="100" y="100" width="824" height="824" rx="185" fill="url(#g)"/>'
        '<rect x="101" y="101" width="822" height="822" rx="184" fill="none" stroke="#3a3d3b" stroke-width="2"/>'
        f"{circles}</svg>\n"
    )


FILES = {
    "mark-on-pitch.svg": lambda: file_svg(dots(False, body=PAPER, apex=VERMILION)),
    "mark-on-paper.svg": lambda: file_svg(dots(False, body=PITCH, apex=VERMILION)),
    "mark-small-on-pitch.svg": lambda: file_svg(dots(True, body=PAPER, apex=VERMILION)),
    "mark-small-on-paper.svg": lambda: file_svg(dots(True, body=PITCH, apex=VERMILION)),
    "mark-mono-paper.svg": lambda: file_svg(dots(False, body=PAPER, apex=PAPER)),
    "mark-mono-pitch.svg": lambda: file_svg(dots(False, body=PITCH, apex=PITCH)),
    "mark-on-vermilion.svg": lambda: file_svg(dots(False, body=PITCH, apex=PAPER)),
    "favicon.svg": lambda: file_svg(dots(True, box=52, body=PAPER, apex=VERMILION).replace("<circle", '<circle transform="translate(6 6)"'), bg=f'<rect width="64" height="64" rx="14" fill="{PITCH}"/>'),
    "app-icon.svg": app_icon,
    "loader.svg": loader_file,
}


def write_files() -> list[str]:
    OUT.mkdir(exist_ok=True)
    for name, make in FILES.items():
        (OUT / name).write_text(make())
    return sorted(FILES)


# Freezes every animation at ?t=<seconds>, to look at one frame.
FRAME_JS = """
const frame = new URLSearchParams(location.search).get('t');
if (frame) document.head.insertAdjacentHTML('beforeend', `<style>*, *::before, *::after { animation-play-state: paused !important; animation-delay: -${+frame}s !important; }</style>`);
"""

# ——— sheet ———
def construction() -> str:
    """The mark at 6x with its lattice, the spacing s, the radius and the clear space."""
    box, pad = 384, 96
    pts, r, s = geometry(False, box)
    W = box + 2 * pad
    P = [(x + pad, y + pad, row) for x, y, row in pts]
    lines = []
    for a in range(len(P)):
        for c in range(a + 1, len(P)):
            if abs(math.dist(P[a][:2], P[c][:2]) - s) < 0.5:
                lines.append(f'<line x1="{P[a][0]:.1f}" y1="{P[a][1]:.1f}" x2="{P[c][0]:.1f}" y2="{P[c][1]:.1f}"/>')
    left, right = min(p[0] for p in P) - r, max(p[0] for p in P) + r
    top, bottom = min(p[1] for p in P) - r, max(p[1] for p in P) + r
    clear = f'<rect class="clear" x="{left - s:.1f}" y="{top - s:.1f}" width="{right - left + 2 * s:.1f}" height="{bottom - top + 2 * s:.1f}"/>'
    bbox = f'<rect class="bbox" x="{left:.1f}" y="{top:.1f}" width="{right - left:.1f}" height="{bottom - top:.1f}"/>'
    circles = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{"var(--brand)" if row == 0 else "currentColor"}"/>' for x, y, row in P)
    b0, b1 = P[6], P[7]  # two neighbours on the base row
    dim_y = bottom + 26
    dim = (
        f'<path class="dim" d="M{b0[0]:.1f} {dim_y - 6:.1f}v12M{b1[0]:.1f} {dim_y - 6:.1f}v12M{b0[0]:.1f} {dim_y:.1f}H{b1[0]:.1f}"/>'
        f'<text x="{(b0[0] + b1[0]) / 2:.1f}" y="{dim_y + 22:.1f}" text-anchor="middle">s</text>'
    )
    last = P[9]
    rad = (
        f'<path class="dim" d="M{last[0]:.1f} {last[1]:.1f}H{last[0] + r:.1f}"/>'
        f'<text x="{right + 12:.1f}" y="{last[1] + 5:.1f}">r = 0,34 s</text>'
    )
    cs = f'<text x="{left - s + 8:.1f}" y="{top - s + 20:.1f}">aire = s</text>'
    ang = f'<text x="{P[0][0] + 18:.1f}" y="{P[0][1] - r - 10:.1f}">60°</text>'
    return (
        f'<svg class="construct" viewBox="0 0 {W} {W}" role="img" aria-label="Construcción de la marca">'
        f'{clear}{bbox}<g class="lattice">{"".join(lines)}</g>{circles}{dim}{rad}{cs}{ang}</svg>'
    )


def sheet(css: str, top_d: str, top_m: str) -> str:
    sizes_full = "".join(f'<span class="rung">{inline(px, small=False)}<small>{px}</small></span>' for px in (128, 64, 48, 32, 24))
    sizes_small = "".join(f'<span class="rung">{inline(px, small=True)}<small>{px}</small></span>' for px in (20, 16, 12))
    swatch = lambda cls, body, apex, name: (  # noqa: E731
        f'<figure class="cs {cls}">{inline(96, small=False, body=body, apex=apex)}<figcaption>{name}</figcaption></figure>'
    )
    colors = (
        swatch("on-pitch", PAPER, VERMILION, "sobre negro")
        + swatch("on-paper", PITCH, VERMILION, "sobre papel")
        + swatch("on-red", PITCH, PAPER, "sobre rojo")
        + swatch("on-pitch", PAPER, PAPER, "una tinta, papel")
        + swatch("on-paper", PITCH, PITCH, "una tinta, negro")
    )
    files = "".join(f"<li><code>brand/{name}</code></li>" for name in sorted(FILES))
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>empireo · v2 · marca</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:ital,wdth,wght@0,62..125,100..900;1,62..125,100..900&family=Chivo+Mono:wght@400;500&display=swap">
<style>{css}</style></head>
<body class="brandsheet">
<div class="doc">
  <h1>La marca: Diez</h1>
  <p class="lede">Diez puntos en triángulo, nueve de papel y uno rojo arriba. Son los bloques que recalculan hasta un root; también las nueve esferas y el Empíreo. El rojo aparece una sola vez.</p>
</div>

<section class="bs hero-row">
  <div class="stage on-pitch">{inline(300, small=False, label="empireo")}</div>
  <div class="stage on-pitch wide"><span class="lockup-d xl">{inline(124, small=False)}<span class="wm">empireo</span></span></div>
</section>

<section class="bs two">
  <div><h2>Construcción</h2>
    <p class="muted">Una sola medida, s: la distancia entre dos puntos vecinos. El radio es 0,34 s y el aire mínimo alrededor es s. Dentro de un cuadrado el triángulo sube 0,07 s para que no se vea caído.</p>
    {construction()}</div>
  <div><h2>Tamaños</h2>
    <p class="muted">De 24 px para arriba, diez puntos. Por debajo, seis, más gruesos (r = 0,38 s), para que los huecos no se cierren.</p>
    <div class="ladder big">{sizes_full}</div>
    <div class="ladder big small">{sizes_small}</div>
    <h2 class="gap">Color</h2>
    <p class="muted">El vértice es lo único rojo. En una tinta, la forma alcanza.</p>
    <div class="colors">{colors}</div></div>
</section>

<section class="bs two">
  <div><h2>Con el nombre</h2>
    <p class="muted">El nombre va en Archivo, ancho 66 %, peso 800, en mayúsculas y en rojo. La base de las letras se apoya en la base de los puntos, las mayúsculas miden 0,62 del alto de la marca, y entre marca y nombre queda s.</p>
    <div class="stage on-pitch pad"><span class="lockup-d lg">{inline(66, small=False)}<span class="wm">empireo</span></span></div>
    <div class="stage on-paper pad"><span class="lockup-d lg paper">{inline(66, small=False, body=PITCH)}<span class="wm">empireo</span></span></div>
    <div class="stage on-pitch pad stacked"><span class="lockup-d v">{inline(88, small=False)}<span class="wm">empireo</span></span></div></div>
  <div><h2>En uso</h2>
    <p class="muted">La barra de la app a 1440 y a 390, una pestaña, y el ícono de la app de Mac.</p>
    <div class="usebar B">{top_d}</div>
    <div class="usebar B m">{top_m}</div>
    <div class="uses-row">
      <span class="tab">{inline(16)}<span>simulacion · empireo</span></span>
      <img class="appicon-img" src="brand/app-icon.svg" alt="Ícono de app" width="148" height="148">
      <img class="fav" src="brand/favicon.svg" alt="Favicon" width="48" height="48">
    </div>
    <h2 class="gap">Movimiento</h2>
    <p class="muted">Al cargar, el punto rojo baja al centro y los nueve blancos se abren en tres anillos que giran a su alrededor, el de adentro más rápido. Cada fila del triángulo es un anillo: dos, tres y cuatro. Al terminar, vuelven a su lugar. Bajo 40 px orbitan cinco puntos en dos anillos.</p>
    <div class="loaders"><figure>{orbit(132, "cycle")}<figcaption>ciclo completo</figcaption></figure>
      <figure>{orbit(72)}<figcaption>cargando, 72</figcaption></figure><figure>{orbit(36)}<figcaption>36, seis puntos</figcaption></figure>
      <figure>{orbit(26)}<figcaption>26, en línea</figcaption></figure><figure>{orbit(20)}<figcaption>20, un anillo</figcaption></figure></div></div>
</section>

<section class="bs"><h2>Archivos</h2>
  <p class="muted">Los genera <code>brand.py</code>. Falta el lockup como SVG con el nombre trazado: necesita el archivo de la fuente.</p>
  <ul class="files">{files}</ul>
</section>
<script>{FRAME_JS}</script>
</body></html>
"""


if __name__ == "__main__":
    import build as b

    names = write_files()
    b.LOCKUP = lockup()
    css = b.CSS + (HERE / "screens.css").read_text() + (HERE / "type.css").read_text() + (HERE / "brand.css").read_text() + ORBIT_CSS
    out = HERE / "brand.html"
    out.write_text(sheet(css, b.topbar(False, False, scope="empireo"), b.topbar(False, True)))
    print(f"wrote {len(names)} files to {OUT}")
    print(f"wrote {out} ({out.stat().st_size} bytes)")
