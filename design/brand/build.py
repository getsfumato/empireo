#!/usr/bin/env python3
"""Logo exploration for empireo: the Empyrean mark in two inks, and wordmarks as outlines.

Outputs design/brand/marks/*.svg (each mark at its canonical size) and design/brand/index.html, the specimen page
published as an artifact. Wordmarks are converted to SVG outlines here, on this machine, so the page carries no
font files: Michelangelus (Microsoft / studiogusto) may be installed and used but not distributed, and its TTFs
never enter the repository; Alegreya (OFL) is outlined the same way for the comparison.

    MICHELANGELUS_DIR=/path/to/extracted ALEGREYA_DIR=/path/to/ttfs python3 design/brand/build.py
"""

from __future__ import annotations

import math
import os
import random
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "marks"
OUT.mkdir(exist_ok=True)

PITCH, PAPER, VERMILION, ROBE, MUTED = "#131313", "#e7ebe4", "#e52216", "#bc2925", "#8c928d"

# --------------------------------------------------------------------------------------------- wordmarks


def outline(font_path: Path, text: str, size: float, wght: float | None = None, tracking: float = 0.0) -> tuple[str, float, float]:
    """Text as one SVG path (y down), returning (d, advance width, ascent) at the given pixel size."""
    font = TTFont(font_path)
    if wght is not None and "fvar" in font:
        font = instancer.instantiateVariableFont(font, {"wght": wght})
    glyphs = font.getGlyphSet()
    cmap = font.getBestCmap()
    upem = font["head"].unitsPerEm
    scale = size / upem
    ascent = font["hhea"].ascent * scale
    kern = {}
    if "kern" in font:
        for table in font["kern"].kernTables:
            kern.update(getattr(table, "kernTable", {}))
    x = 0.0
    parts = []
    names = [cmap[ord(ch)] for ch in text]
    for i, name in enumerate(names):
        pen = SVGPathPen(glyphs)
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, 0)))
        parts.append(pen.getCommands())
        x += glyphs[name].width * scale + tracking
        if i + 1 < len(names):
            x += kern.get((name, names[i + 1]), 0) * scale
    return " ".join(parts), x, ascent


def wordmark_svg(d: str, width: float, ascent: float, size: float, color: str, descent_pad: float = 0.3) -> str:
    h = size * (1 + descent_pad)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -{ascent:.1f} {width:.1f} {h:.1f}" style="width:min(100%,{width:.0f}px);height:auto" '
        f'role="img" aria-label="empireo"><path d="{d}" fill="{color}"/></svg>'
    )


# --------------------------------------------------------------------------------------------- marks


def _jitter(rng: random.Random, points: list[tuple[float, float]], amount: float, steps: int = 2) -> str:
    out = []
    n = len(points)
    for i in range(n):
        x0, y0 = points[i]
        x1, y1 = points[(i + 1) % n]
        for s in range(steps):
            t = s / steps
            j = 0 if s == 0 else 1
            out.append(f"{x0 + (x1 - x0) * t + rng.uniform(-amount, amount) * j:.2f},{y0 + (y1 - y0) * t + rng.uniform(-amount, amount) * j:.2f}")
    return "M" + " L".join(out) + " Z"


def _arc_band(rng, cx, cy, r, thickness, a0, a1, jitter, steps=8) -> str:
    outer = [(cx + (r + thickness / 2) * math.cos(a0 + (a1 - a0) * j / steps), cy + (r + thickness / 2) * math.sin(a0 + (a1 - a0) * j / steps)) for j in range(steps + 1)]
    inner = [(cx + (r - thickness / 2) * math.cos(a1 - (a1 - a0) * j / steps), cy + (r - thickness / 2) * math.sin(a1 - (a1 - a0) * j / steps)) for j in range(steps + 1)]
    return _jitter(rng, outer + inner, jitter, 1)


def mark_rings(size: int, ink: str, accent: str, rings: int = 4, jitter: float | None = None, seed: int = 21, gaps: bool = True) -> str:
    """The Empyrean: concentric cut rings around a red point. Fewer rings and no jitter at small sizes."""
    rng = random.Random(seed)
    c = size / 2
    j = (size / 90) if jitter is None else jitter
    r_max = size * 0.45
    r_min = size * 0.16
    parts = []
    for i in range(rings):
        r = r_min + (r_max - r_min) * i / max(1, rings - 1) if rings > 1 else r_max
        thickness = size * (0.075 - i * 0.008)
        n = 3 + i if gaps else 1
        gap_at = rng.randrange(n) if gaps else -1
        for k in range(n):
            if k == gap_at:
                continue
            a0 = 2 * math.pi * k / n + (rng.uniform(0.03, 0.09) if gaps else 0)
            a1 = 2 * math.pi * (k + 1) / n - (rng.uniform(0.05, 0.14) if gaps else 0.0001)
            parts.append(f'<path d="{_arc_band(rng, c, c, r, thickness, a0, a1, j)}" fill="{ink}"/>')
    parts.append(f'<circle cx="{c}" cy="{c}" r="{size * 0.075:.2f}" fill="{accent}"/>')
    return "".join(parts)


def mark_point(size: int, ink: str, accent: str, seed: int = 5) -> str:
    """One thick broken ring, one red point: the minimal Empyrean."""
    rng = random.Random(seed)
    c = size / 2
    parts = []
    r = size * 0.36
    thickness = size * 0.12
    gap0 = rng.uniform(0, 2 * math.pi)
    parts.append(f'<path d="{_arc_band(rng, c, c, r, thickness, gap0 + 0.35, gap0 + 2 * math.pi - 0.35, size / 110, 14)}" fill="{ink}"/>')
    parts.append(f'<circle cx="{c}" cy="{c}" r="{size * 0.11:.2f}" fill="{accent}"/>')
    return "".join(parts)


def mark_e(size: int, ink: str, accent: str, seed: int = 9) -> str:
    """The lowercase e as a cut ring: the bar is the ring's chord, the opening sits at the lower right; red counter."""
    rng = random.Random(seed)
    c = size / 2
    r = size * 0.36
    t = size * 0.13
    parts = []
    # ring from the bar's right end, over the top, down the left and round the bottom to a lower-right opening
    a0 = 0.0
    a1 = -(2 * math.pi - 0.95)
    parts.append(f'<path d="{_arc_band(rng, c, c, r, t, a0, a1, size / 120, 18)}" fill="{ink}"/>')
    # the bar: from the inner left edge to the ring's right end, at the ring's centre line
    bar = [(c - r + t / 2, c - t / 2), (c + r + t / 2, c - t / 2), (c + r + t / 2, c + t / 2), (c - r + t / 2, c + t / 2)]
    parts.append(f'<path d="{_jitter(rng, bar, size / 120, 1)}" fill="{ink}"/>')
    parts.append(f'<circle cx="{c}" cy="{c - r * 0.42:.2f}" r="{size * 0.07:.2f}" fill="{accent}"/>')
    return "".join(parts)


def mark_rays(size: int, ink: str, accent: str, seed: int = 23) -> str:
    """The point of light with cut rays."""
    rng = random.Random(seed)
    c = size / 2
    parts = []
    for k in range(14):
        a = 2 * math.pi * k / 14 + rng.uniform(-0.05, 0.05)
        r0, r1 = size * 0.22, size * rng.uniform(0.38, 0.47)
        w = size * 0.035
        nx, ny = -math.sin(a) * w, math.cos(a) * w
        pts = [(c + r0 * math.cos(a) + nx, c + r0 * math.sin(a) + ny), (c + r1 * math.cos(a) + nx * 0.4, c + r1 * math.sin(a) + ny * 0.4),
               (c + r1 * math.cos(a) - nx * 0.4, c + r1 * math.sin(a) - ny * 0.4), (c + r0 * math.cos(a) - nx, c + r0 * math.sin(a) - ny)]
        parts.append(f'<path d="{_jitter(rng, pts, size / 140, 1)}" fill="{ink}"/>')
    parts.append(f'<circle cx="{c}" cy="{c}" r="{size * 0.15:.2f}" fill="{accent}"/>')
    return "".join(parts)


def mark_spiral(size: int, ink: str, accent: str, seed: int = 31) -> str:
    """Rings whose gaps turn with the radius: the spheres in motion."""
    rng = random.Random(seed)
    c = size / 2
    parts = []
    for i in range(4):
        r = size * (0.16 + 0.095 * i)
        thickness = size * (0.07 - i * 0.006)
        gap = 0.9 + i * 1.25
        parts.append(f'<path d="{_arc_band(rng, c, c, r, thickness, gap + 0.32, gap + 2 * math.pi - 0.32, size / 100, 16)}" fill="{ink}"/>')
    parts.append(f'<circle cx="{c}" cy="{c}" r="{size * 0.07:.2f}" fill="{accent}"/>')
    return "".join(parts)


MARKS = {
    "rings": ("Rings", "Four concentric rings cut with a gouge, a red point at the centre: the Empyrean as Doré drew it. Fewest rings at 16px.", mark_rings),
    "point": ("Point", "One broken ring, one red point. The minimal version; survives 16px and a favicon.", mark_point),
    "e": ("Cut e", "A lowercase e drawn as a cut ring with its bar; reads as a letter at 24px and as a ring at 16px. The red counter is the point of light.", mark_e),
    "spiral": ("Spheres", "Four rings whose gaps turn with the radius: the spheres in motion around the point.", mark_spiral),
    "rays": ("Rays", "The point of light with cut rays: the sun of the Paradiso, two inks.", mark_rays),
}


def svg(size: int, body: str, bg: str | None = None, label: str = "") -> str:
    rect = f'<rect width="{size}" height="{size}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}" role="img" aria-label="{label}">{rect}{body}</svg>'


def render_mark(key: str, size: int, ink: str, accent: str) -> str:
    fn = MARKS[key][2]
    if key == "rings":
        if size <= 16:
            return fn(size, ink, accent, rings=2, jitter=0, gaps=False)
        if size <= 32:
            return fn(size, ink, accent, rings=3, jitter=0)
        return fn(size, ink, accent)
    if key == "spiral" and size <= 24:
        return mark_point(size, ink, accent)
    return fn(size, ink, accent)


# --------------------------------------------------------------------------------------------- page

FONTS_CSS = "https://fonts.googleapis.com/css2?family=Alegreya:ital,wght@0,400;0,500;0,700;1,400&family=Alegreya+SC:wght@400;500&family=Alegreya+Sans:wght@400;500&family=Chivo+Mono:wght@400&display=swap"

CSS = """
:root { color-scheme: dark; --pitch:#131313; --soot:#191a19; --smoke:#242625; --ash:#373a38; --lit:#e7ebe4; --veiled:#acb2ac; --muted:#8c928d; --vermilion:#e52216; --robe:#bc2925;
  --text:"Alegreya","Iowan Old Style",Georgia,serif; --sc:"Alegreya SC",Georgia,serif; --ui:"Alegreya Sans","Gill Sans",system-ui,sans-serif; --mono:"Chivo Mono",Menlo,monospace; }
*{box-sizing:border-box} body{margin:0;background:var(--pitch);color:var(--veiled);font:400 16px/1.5 var(--ui)}
.wrap{max-width:1180px;margin:0 auto;padding:2.5rem max(16px,env(safe-area-inset-left,0px)) 5rem max(16px,env(safe-area-inset-right,0px));display:grid;gap:2.6rem}
h1{font:700 2.2rem/1.1 var(--text);color:var(--vermilion);margin:0} h2{font:500 1.35rem/1.2 var(--text);color:var(--lit);margin:0 0 .4rem}
h3{font:500 1rem/1.3 var(--sc);letter-spacing:.04em;color:var(--lit);margin:0 0 .3rem}
p{margin:0;max-width:66ch} .read{font-family:var(--text);font-size:1.05rem;color:var(--veiled)} .muted{color:var(--muted)} .mono{font-family:var(--mono);font-size:.85em}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(13rem,1fr));gap:1.4rem}
.grid.one{grid-template-columns:minmax(0,1fr)} .grid.two{grid-template-columns:repeat(auto-fit,minmax(22rem,1fr))}
.ground svg[style]{flex:1 1 auto;min-width:0}
.card{display:grid;gap:.6rem;border-top:1px solid var(--ash);padding-top:.9rem}
.row{display:flex;align-items:center;gap:1rem;flex-wrap:wrap}
.ground{display:flex;align-items:center;gap:.9rem;padding:.9rem;border:1px solid var(--ash);border-radius:4px;flex-wrap:wrap}
.ground.paper{background:var(--lit);border-color:var(--lit)} .ground.pitch{background:var(--pitch)}
.ground svg{display:block;flex:none} .sizes{display:flex;align-items:flex-end;gap:1.1rem;flex-wrap:wrap}
.sizes figure{margin:0;display:grid;gap:.3rem;justify-items:center} .sizes figcaption{font-family:var(--mono);font-size:.7rem;color:var(--muted)}
.lockup{display:flex;align-items:center;gap:.9rem} .lockup svg{display:block}
table{border-collapse:collapse;font-size:.92rem} td,th{text-align:left;padding:.35rem 1rem .35rem 0;border-bottom:1px solid var(--smoke);vertical-align:top} th{font-family:var(--sc);font-weight:500;letter-spacing:.04em;font-size:.8rem;color:var(--muted)}
@media (max-width:640px){.sizes{gap:.7rem}}
"""


def build() -> None:
    mich = Path(os.environ.get("MICHELANGELUS_DIR", ""))
    aleg = Path(os.environ.get("ALEGREYA_DIR", ""))
    faces = []
    if mich.exists():
        faces += [("Michelangelus Regular", mich / "Michelangelus-Regular.ttf", None), ("Michelangelus Bold", mich / "Michelangelus-Bold.ttf", None), ("Michelangelus Italic", mich / "Michelangelus-Italic.ttf", None)]
    if aleg.exists():
        faces += [("Alegreya Bold", aleg / "Alegreya.ttf", 700), ("Alegreya Medium", aleg / "Alegreya.ttf", 500)]

    # marks to files
    for key in MARKS:
        for ground, bg, ink, accent in (("pitch", PITCH, PAPER, VERMILION), ("paper", PAPER, PITCH, VERMILION)):
            for size in (16, 32, 64, 160):
                (OUT / f"mark-{key}-{ground}-{size}.svg").write_text(svg(size, render_mark(key, size, ink, accent), bg, f"empireo mark: {MARKS[key][0]}"), encoding="utf-8")
    # wordmarks to files (outlines)
    words = []
    for label, path, wght in faces:
        d, w, asc = outline(path, "empireo", 96, wght)
        slug = label.lower().replace(" ", "-")
        (OUT / f"wordmark-{slug}-vermilion.svg").write_text(wordmark_svg(d, w, asc, 96, VERMILION), encoding="utf-8")
        (OUT / f"wordmark-{slug}-pitch.svg").write_text(wordmark_svg(d, w, asc, 96, PITCH), encoding="utf-8")
        words.append((label, d, w, asc))

    # page
    parts = [f'<title>empireo logo exploration</title><meta charset="utf-8"><meta name="claude:viewport-fit-sides" content="cover"><link rel="stylesheet" href="{FONTS_CSS}"><style>{CSS}</style><main class="wrap">']
    parts.append('<header><h1>empireo · logo</h1><p class="read">Five candidate marks in two inks (paper and vermilion on the cover\'s black), each at 16, 32, 64 and 160px on both grounds, then the wordmark in four faces as vector outlines, then lockups. Everything is SVG and lives in <span class="mono">design/brand/marks/</span>.</p></header>')
    parts.append('<section><h2>Marks</h2><div class="grid">')
    for key, (name, why, _) in MARKS.items():
        parts.append(f'<div class="card"><h3>{name}</h3><p class="muted" style="font-size:.9rem">{why}</p>')
        for ground, bg, ink, accent in (("pitch", PITCH, PAPER, VERMILION), ("paper", PAPER, PITCH, VERMILION)):
            parts.append(f'<div class="ground {ground}"><div class="sizes">')
            for size in (16, 32, 64, 160):
                parts.append(f'<figure>{svg(size, render_mark(key, size, ink, accent), None, name)}<figcaption style="color:{MUTED}">{size}</figcaption></figure>')
            parts.append("</div></div>")
        parts.append("</div>")
    parts.append("</div></section>")
    parts.append('<section><h2>Wordmark</h2><p class="read">Set at 96px and converted to outlines on this machine. Michelangelus may be installed and used but not distributed, so no font file travels with this page or with the product; the outlines are the artwork. Alegreya (OFL) is the face the product already uses.</p><div class="grid two" style="margin-top:1rem">')
    for label, d, w, asc in words:
        parts.append(f'<div class="card"><h3>{label}</h3><div class="ground pitch">{wordmark_svg(d, w, asc, 96, VERMILION)}</div><div class="ground paper">{wordmark_svg(d, w, asc, 96, PITCH)}</div></div>')
    parts.append("</div></section>")
    parts.append('<section><h2>Lockups</h2><p class="read">Mark at 40px beside the wordmark at 40px, mark and type sharing the baseline band.</p><div class="grid two" style="margin-top:1rem">')
    for key in ("rings", "point", "e"):
        for label, d, w, asc in words[:2] + words[-2:-1]:
            dd, ww, aa = outline_cache[label] if False else (d, w, asc)
            scale = 40 / 96
            parts.append(f'<div class="card"><h3>{MARKS[key][0]} · {label}</h3><div class="ground pitch"><div class="lockup">{svg(40, render_mark(key, 40, PAPER, VERMILION), None, "mark")}'
                         f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -{asc:.1f} {w:.1f} {96 * 1.3:.1f}" height="{40 * 1.3:.0f}"><path d="{d}" fill="{VERMILION}"/></svg></div></div>'
                         f'<div class="ground paper"><div class="lockup">{svg(40, render_mark(key, 40, PITCH, VERMILION), None, "mark")}'
                         f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -{asc:.1f} {w:.1f} {96 * 1.3:.1f}" height="{40 * 1.3:.0f}"><path d="{d}" fill="{PITCH}"/></svg></div></div></div>')
    parts.append("</div></section>")
    parts.append('<section><h2>Licence note</h2><table><tr><th>Face</th><th>Licence</th><th>In the product</th><th>In the logo</th></tr>'
                 '<tr><td>Michelangelus 1.10 (Microsoft / studiogusto, 2026)</td><td>Microsoft Software License Terms: install and use on your devices, perpetual; no distribution or sublicensing, no publishing for others to copy, not for commercial software hosting services. Embedding bits: installable (fsType 0).</td><td>No: a web font is a distributed copy.</td><td>Yes, as outlines produced on your own machine; the TTFs stay out of the repository.</td></tr>'
                 '<tr><td>Alegreya (Huerta Tipográfica)</td><td>SIL Open Font License 1.1</td><td>Yes, from Google Fonts or self-hosted.</td><td>Yes, outlines or live text.</td></tr></table>'
                 '<p class="muted" style="margin-top:.8rem;font-size:.9rem">This is a reading of the licence text, not legal advice. If the logo is ever registered as a trademark, confirm the outline use with the Fabbrica di San Pietro or Microsoft.</p></section>')
    parts.append("</main>")
    (ROOT / "index.html").write_text("".join(parts), encoding="utf-8")
    print(f"marks: {len(list(OUT.glob('mark-*.svg')))} · wordmarks: {len(words)} · page: {ROOT / 'index.html'}")


outline_cache: dict = {}

if __name__ == "__main__":
    build()
