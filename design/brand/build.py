#!/usr/bin/env python3
"""The empireo logo: the Empyrean rings beside "empireo" set in Michelangelus Bold.

Builds design/brand/logo/*.svg (the canonical files) and design/brand/index.html (the specimen page published as an
artifact). The wordmark is converted to outlines here, on the author's machine: Michelangelus (Microsoft / studiogusto)
may be installed and used but not distributed, so its TTFs never enter the repository and no font file travels with
the page or the product. The outlines are the artwork.

    MICHELANGELUS_DIR=/path/to/extracted uv run --no-project --with fonttools python3 design/brand/build.py
"""

from __future__ import annotations

import math
import os
import random
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "logo"
OUT.mkdir(exist_ok=True)

PITCH, PAPER, VERMILION, ROBE = "#131313", "#e7ebe4", "#e52216", "#bc2925"
MUTED, VERDIGRIS, OCHRE, ASH = "#8c928d", "#7d9177", "#ae8554", "#373a38"
TAU = math.tau
GOLDEN = math.radians(137.508)

# ------------------------------------------------------------------------------------------------ the wordmark

WORD = "empireo"


class _Flat(BasePen):
    """Flattens a glyph to polygons, one per contour, in font units (y up)."""

    def __init__(self, glyph_set):
        super().__init__(glyph_set)
        self.polys: list[list[tuple[float, float]]] = []
        self.cur: list[tuple[float, float]] = []

    def _moveTo(self, p):
        self.cur = [p]

    def _lineTo(self, p):
        self.cur.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur[-1]
        for i in range(1, 9):
            t = i / 8
            u = 1 - t
            self.cur.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                             u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))

    def _closePath(self):
        if self.cur:
            self.polys.append(self.cur)
            self.cur = []

    def _endPath(self):
        self._closePath()


def _crossings(polys, y):
    xs = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    return sorted(xs)


class Face:
    """Michelangelus Bold measured and outlined at 100px: everything the lockup needs, in units of the em."""

    def __init__(self, path: Path):
        font = TTFont(path)
        self.glyphs = font.getGlyphSet()
        self.cmap = font.getBestCmap()
        self.upem = font["head"].unitsPerEm
        os2 = font["OS/2"]
        self.x_height = os2.sxHeight / self.upem
        self.cap_height = os2.sCapHeight / self.upem
        self.kern: dict = {}
        if "kern" in font:
            for table in font["kern"].kernTables:
                self.kern.update(getattr(table, "kernTable", {}))
        # measurements on the i: stem at mid x-height, the tittle's box; on the d: the ascender
        i_name = self.cmap[ord("i")]
        pen = _Flat(self.glyphs)
        self.glyphs[i_name].draw(pen)
        xs = _crossings(pen.polys, os2.sxHeight / 2)
        self.stem = (xs[1] - xs[0]) / self.upem
        tittle_index = max(range(len(pen.polys)), key=lambda k: min(y for _, y in pen.polys[k]))
        self.tittle_index = tittle_index
        ty = [y for _, y in pen.polys[tittle_index]]
        tx = [x for x, _ in pen.polys[tittle_index]]
        self.tittle = (max(tx) - min(tx)) / self.upem  # the dot's width, in em
        self.tittle_top = max(ty) / self.upem
        dpen = _Flat(self.glyphs)
        self.glyphs[self.cmap[ord("d")]].draw(dpen)
        self.ascender = max(y for poly in dpen.polys for _, y in poly) / self.upem
        ppen = _Flat(self.glyphs)
        self.glyphs[self.cmap[ord("p")]].draw(ppen)
        self.descender = -min(y for poly in ppen.polys for _, y in poly) / self.upem
        # outlines at 100px, baseline at y=0, y down
        size = 100.0
        scale = size / self.upem
        x = 0.0
        main, tittle = [], ""
        names = [self.cmap[ord(ch)] for ch in WORD]
        for n, name in enumerate(names):
            spen = SVGPathPen(self.glyphs)
            self.glyphs[name].draw(TransformPen(spen, (scale, 0, 0, -scale, x, 0)))
            d = spen.getCommands()
            if name == i_name:
                contours = ["M" + c for c in d.split("M") if c]
                tittle = contours[tittle_index]
                main.append(" ".join(c for k, c in enumerate(contours) if k != tittle_index))
            else:
                main.append(d)
            x += self.glyphs[name].width * scale
            if n + 1 < len(names):
                x += self.kern.get((name, names[n + 1]), 0) * scale
        self.d_main = " ".join(main)
        self.d_tittle = tittle
        self.advance = x / size  # em


def wordmark(face: Face, S: float, fill: str, tittle_fill: str | None = None, x: float = 0.0, y: float = 0.0) -> str:
    """The word at S px, baseline at y, y down."""
    k = S / 100
    t = tittle_fill or fill
    return (f'<g transform="translate({x:.2f},{y:.2f}) scale({k:.5f})"><path d="{face.d_main}" fill="{fill}"/>'
            f'<path d="{face.d_tittle}" fill="{t}"/></g>')


# ------------------------------------------------------------------------------------------------ the mark


def band(cx, cy, r, t, a0, a1, skew=0.0) -> str:
    """One arc band from a0 to a1 (radians, y down, clockwise); both cut ends lean by `skew`, like a gouge."""
    steps = max(4, int(abs(a1 - a0) * 8))
    ro, ri = r + t / 2, r - t / 2
    pts = [(cx + ro * math.cos(a0 + (a1 - a0) * j / steps + skew), cy + ro * math.sin(a0 + (a1 - a0) * j / steps + skew)) for j in range(steps + 1)]
    pts += [(cx + ri * math.cos(a1 - (a1 - a0) * j / steps), cy + ri * math.sin(a1 - (a1 - a0) * j / steps)) for j in range(steps + 1)]
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def ring(cx, cy, r, t, segs, opening, base, cut, skew) -> list[str]:
    """A ring with one opening centred on `base`. opening=None: the opening is one of `segs` equal parts and the
    other parts are separated by cuts; otherwise the opening is `opening` radians wide and the rest is split into
    `segs` parts."""
    cut_a = cut * t / r
    if opening is None:
        span = TAU / segs
        start = base + span / 2
        parts = [(start + span * k + cut_a / 2, start + span * (k + 1) - cut_a / 2) for k in range(segs - 1)]
    else:
        a0, a1 = base + opening / 2, base + TAU - opening / 2
        span = (a1 - a0) / segs
        parts = [(a0 + span * k + (cut_a / 2 if k else 0), a0 + span * (k + 1) - (cut_a / 2 if k < segs - 1 else 0)) for k in range(segs)]
    return [band(cx, cy, r, t, s0, s1, skew) for s0, s1 in parts]


# tiers: box units, red point radius, rings as (centreline r, thickness, segments, opening), cut width (× t), lean
TIERS = {
    "xl": dict(box=100, point=8.7, rings=[(16.0, 7.5, 3, None), (25.67, 6.7, 4, None), (35.33, 5.9, 5, None), (45.0, 5.1, 6, None)], cut=0.55, skew=0.03),
    "l": dict(box=64, point=5.6, rings=[(12.0, 4.4, 3, None), (20.0, 4.0, 4, None), (28.0, 3.6, 5, None)], cut=0.55, skew=0.03),
    "m": dict(box=32, point=3.5, rings=[(7.5, 2.5, 1, math.radians(95)), (12.5, 2.5, 2, math.radians(80))], cut=0.9, skew=0.0),
    "s": dict(box=16, point=2.5, rings=[(6.0, 2.0, 1, math.radians(80))], cut=0.0, skew=0.0),
}
BASE = math.radians(20)  # the inner opening faces the lower right; each ring turns by the golden angle


def tier_for(px: float) -> str:
    return "s" if px <= 20 else "m" if px <= 40 else "l" if px <= 72 else "xl"


def mark_body(tier: str, ink: str, accent: str, spec: dict | None = None) -> str:
    spec = spec or TIERS[tier]
    c = spec["box"] / 2
    paths = []
    for i, (r, t, segs, opening) in enumerate(spec["rings"]):
        paths += ring(c, c, r, t, segs, opening, BASE + i * GOLDEN, spec["cut"], spec["skew"])
    body = f'<path d="{" ".join(paths)}" fill="{ink}"/>'
    body += f'<circle cx="{c}" cy="{c}" r="{spec["point"]}" fill="{accent}"/>'
    return body


def mark_svg(px: float, ink: str, accent: str, tier: str | None = None, bg: str | None = None, inset: float = 1.0, radius: float = 0.0, spec: dict | None = None, label: str = "empireo") -> str:
    tier = tier or tier_for(px * inset)
    box = (spec or TIERS[tier])["box"]
    k = px * inset / box
    o = (px - px * inset) / 2
    rect = f'<rect width="{px}" height="{px}" rx="{radius}" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {px} {px}" width="{px}" height="{px}" role="img" aria-label="{label}">'
            f'{rect}<g transform="translate({o:.3f},{o:.3f}) scale({k:.5f})">{mark_body(tier, ink, accent, spec)}</g></svg>')


# the mark as first explored (random cuts, seed 21), kept for the comparison


def _explored(size, ink, accent, rings=4, seed=21):
    rng = random.Random(seed)
    c = size / 2
    r_max, r_min = size * 0.45, size * 0.16
    out = []
    for i in range(rings):
        r = r_min + (r_max - r_min) * i / max(1, rings - 1)
        thickness = size * (0.075 - i * 0.008)
        n = 3 + i
        gap_at = rng.randrange(n)
        for k in range(n):
            if k == gap_at:
                continue
            a0 = TAU * k / n + rng.uniform(0.03, 0.09)
            a1 = TAU * (k + 1) / n - rng.uniform(0.05, 0.14)
            rng.uniform(0, 1)  # keep the old stream shape
            out.append(band(c, c, r, thickness, a0, a1))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}"><path d="{" ".join(out)}" fill="{ink}"/><circle cx="{c}" cy="{c}" r="{size * 0.075:.2f}" fill="{accent}"/></svg>'


OPEN = dict(box=100, point=8.7, rings=[(17.0, 8.5, 2, None), (30.0, 7.5, 3, None), (43.0, 6.5, 4, None)], cut=0.7, skew=0.03)

# ------------------------------------------------------------------------------------------------ lockups


def lockup_h(face: Face, S: float, ink: str, accent: str, word_fill: str, tittle_fill: str | None = None, tier: str | None = None,
             bg: str | None = None, pad: float = 0.0, label: str = "empireo") -> tuple[str, float, float]:
    """Mark beside the word at S px: mark height = the ascender, centred on the x-height; gap = three stems."""
    D = face.ascender * S
    gap = 3 * face.stem * S
    top, bottom = -(face.tittle_top + 0.03) * S, (face.descender + 0.03) * S
    W = face.advance * S
    width, height = D + gap + W, bottom - top
    cy = -face.x_height / 2 * S
    tier = tier or tier_for(D)
    box = TIERS[tier]["box"]
    vb = f'{-pad:.2f} {top - pad:.2f} {width + 2 * pad:.2f} {height + 2 * pad:.2f}'
    rect = f'<rect x="{-pad:.2f}" y="{top - pad:.2f}" width="{width + 2 * pad:.2f}" height="{height + 2 * pad:.2f}" fill="{bg}"/>' if bg else ""
    body = (f'<g transform="translate(0,{cy - D / 2:.3f}) scale({D / box:.5f})">{mark_body(tier, ink, accent)}</g>'
            + wordmark(face, S, word_fill, tittle_fill, x=D + gap))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" width="{width + 2 * pad:.1f}" height="{height + 2 * pad:.1f}" role="img" aria-label="{label}">{rect}{body}</svg>',
            width + 2 * pad, height + 2 * pad)


def lockup_v(face: Face, S: float, ink: str, accent: str, word_fill: str, tittle_fill: str | None = None, bg: str | None = None, pad: float = 0.0,
             label: str = "empireo") -> tuple[str, float, float]:
    """Mark above the word, centred: mark = 1.2 em wide, gap = one x-height."""
    D = 1.2 * S
    gap = face.x_height * S
    W = face.advance * S
    width = max(D, W)
    top = 0.0
    word_base = D + gap + face.tittle_top * S
    height = word_base + (face.descender + 0.03) * S
    box = TIERS["xl"]["box"]
    vb = f'{-pad:.2f} {-pad:.2f} {width + 2 * pad:.2f} {height + 2 * pad:.2f}'
    rect = f'<rect x="{-pad:.2f}" y="{-pad:.2f}" width="{width + 2 * pad:.2f}" height="{height + 2 * pad:.2f}" fill="{bg}"/>' if bg else ""
    body = (f'<g transform="translate({(width - D) / 2:.3f},{top:.3f}) scale({D / box:.5f})">{mark_body("xl", ink, accent)}</g>'
            + wordmark(face, S, word_fill, tittle_fill, x=(width - W) / 2, y=word_base))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" width="{width + 2 * pad:.1f}" height="{height + 2 * pad:.1f}" role="img" aria-label="{label}">{rect}{body}</svg>',
            width + 2 * pad, height + 2 * pad)


def fluid(svg_text: str, max_px: float) -> str:
    """Let an SVG with width/height attributes scale down inside its card."""
    return svg_text.replace(' role="img"', f' style="width:min(100%,{max_px:.0f}px);height:auto" role="img"', 1)


# ------------------------------------------------------------------------------------------------ files


def write_files(face: Face) -> list[tuple[str, str]]:
    files: list[tuple[str, str]] = []

    def put(name: str, text: str, use: str):
        (OUT / name).write_text(text, encoding="utf-8")
        files.append((name, use))

    for tier, px in (("xl", 160), ("l", 64), ("m", 32), ("s", 16)):
        put(f"mark-{tier}-on-pitch.svg", mark_svg(px, PAPER, VERMILION, tier), f"Mark for dark grounds, {tier.upper()} construction ({'over 72' if tier == 'xl' else '41 to 72' if tier == 'l' else '21 to 40' if tier == 'm' else 'up to 20'} px).")
        put(f"mark-{tier}-on-paper.svg", mark_svg(px, PITCH, VERMILION, tier), f"Mark for light grounds, {tier.upper()} construction.")
    put("mark-mono-paper.svg", mark_svg(160, PAPER, PAPER, "xl"), "One ink, paper: reverse printing, embroidery, stamps.")
    put("mark-mono-pitch.svg", mark_svg(160, PITCH, PITCH, "xl"), "One ink, black.")
    put("mark-mono-vermilion.svg", mark_svg(160, VERMILION, VERMILION, "xl"), "One ink, red: the seal.")
    put("favicon.svg", mark_svg(16, PAPER, VERMILION, "s", bg=PITCH, inset=0.875, radius=3), "Favicon: black tile, the S construction. Also the source for favicon.ico at 16 and 32.")
    put("favicon-32.svg", mark_svg(32, PAPER, VERMILION, "m", bg=PITCH, inset=0.8125, radius=5), "Favicon at 32, the M construction.")
    put("apple-touch-icon.svg", mark_svg(180, PAPER, VERMILION, "xl", bg=PITCH, inset=0.7), "Apple touch icon source (180, iOS rounds the corners).")
    put("icon-512.svg", mark_svg(512, PAPER, VERMILION, "xl", bg=PITCH, inset=0.62), "PWA / maskable icon source and the avatar: the mark sits inside the circle-safe zone.")
    for fill, slug in ((VERMILION, "vermilion"), (PITCH, "pitch"), (PAPER, "paper")):
        W, H = face.advance * 100, (face.tittle_top + face.descender + 0.06) * 100
        put(f"wordmark-{slug}.svg", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {-(face.tittle_top + 0.03) * 100:.2f} {W:.2f} {H:.2f}" width="{W:.1f}" height="{H:.1f}" role="img" aria-label="empireo">{wordmark(face, 100, fill)}</svg>',
            f"Wordmark, Michelangelus Bold outlines, {slug}.")
    for slug, fill, tfill in (("pitch-tittle", PITCH, VERMILION), ("paper-tittle", PAPER, VERMILION)):
        W, H = face.advance * 100, (face.tittle_top + face.descender + 0.06) * 100
        put(f"wordmark-{slug}.svg", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {-(face.tittle_top + 0.03) * 100:.2f} {W:.2f} {H:.2f}" width="{W:.1f}" height="{H:.1f}" role="img" aria-label="empireo">{wordmark(face, 100, fill, tfill)}</svg>',
            f"Wordmark in {slug.split('-')[0]} with the tittle in red.")
    for tier, S in (("xl", 200), ("m", 48), ("s", 24)):
        put(f"lockup-h-{tier}-on-pitch.svg", lockup_h(face, S, PAPER, VERMILION, VERMILION, tier=tier)[0], f"Horizontal lockup for dark grounds, {tier.upper()} mark (word at {S}px).")
        put(f"lockup-h-{tier}-on-paper.svg", lockup_h(face, S, PITCH, VERMILION, PITCH, VERMILION, tier=tier)[0], f"Horizontal lockup for light grounds, {tier.upper()} mark, red tittle.")
    put("lockup-v-on-pitch.svg", lockup_v(face, 200, PAPER, VERMILION, VERMILION)[0], "Stacked lockup for dark grounds.")
    put("lockup-v-on-paper.svg", lockup_v(face, 200, PITCH, VERMILION, PITCH, VERMILION)[0], "Stacked lockup for light grounds.")
    og, ow, oh = lockup_v(face, 150, PAPER, VERMILION, VERMILION)
    inner = og.split(">", 1)[1].rsplit("</svg>", 1)[0]
    put("og-image.svg", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630" role="img" aria-label="empireo"><rect width="1200" height="630" fill="{PITCH}"/>'
        f'<g transform="translate({(1200 - ow) / 2:.1f},{(630 - oh) / 2:.1f})">{inner}</g></svg>', "Open Graph image source, 1200 × 630.")
    return files


# ------------------------------------------------------------------------------------------------ page

FONTS_CSS = "https://fonts.googleapis.com/css2?family=Alegreya:ital,wght@0,400;0,500;0,700;1,400&family=Alegreya+SC:wght@400;500&family=Alegreya+Sans:wght@400;500&family=Chivo+Mono:wght@400&display=swap"

CSS = """
:root { color-scheme: dark; --pitch:#131313; --soot:#191a19; --smoke:#242625; --ash:#373a38; --lit:#e7ebe4; --veiled:#acb2ac; --muted:#8c928d; --vermilion:#e52216; --robe:#bc2925; --verdigris:#7d9177; --ochre:#ae8554;
  --text:"Alegreya","Iowan Old Style",Georgia,serif; --sc:"Alegreya SC",Georgia,serif; --ui:"Alegreya Sans","Gill Sans",system-ui,sans-serif; --mono:"Chivo Mono",Menlo,monospace; }
*{box-sizing:border-box} body{margin:0;background:var(--pitch);color:var(--veiled);font:400 16px/1.5 var(--ui)}
.wrap{max-width:1180px;margin:0 auto;padding:2.5rem max(16px,env(safe-area-inset-left,0px)) 5rem max(16px,env(safe-area-inset-right,0px));display:grid;gap:3rem} .wrap>*{min-width:0}
h1{font:700 2.2rem/1.1 var(--text);color:var(--vermilion);margin:0} h2{font:500 1.4rem/1.2 var(--text);color:var(--lit);margin:0 0 .5rem}
h3{font:500 1rem/1.3 var(--sc);letter-spacing:.04em;color:var(--lit);margin:0 0 .3rem}
p{margin:0;max-width:66ch} .read{font-family:var(--text);font-size:1.05rem;color:var(--veiled)} .muted{color:var(--muted)} .mono{font-family:var(--mono);font-size:.85em}
.small{font-size:.9rem} .pick{color:var(--verdigris)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:1.4rem} .grid.two{grid-template-columns:repeat(auto-fit,minmax(21rem,1fr))} .grid.three{grid-template-columns:repeat(auto-fit,minmax(16rem,1fr))}
.card{display:grid;gap:.6rem;border-top:1px solid var(--ash);padding-top:.9rem;align-content:start;min-width:0}
.ground{display:flex;align-items:center;gap:1rem;padding:1rem;border:1px solid var(--ash);border-radius:4px;flex-wrap:wrap;min-width:0}
.ground.paper{background:var(--lit);border-color:var(--lit)} .ground.pitch{background:var(--pitch)} .ground.center{justify-content:center}
.ground svg{display:block;flex:none;max-width:100%} .ground svg[style]{flex:1 1 auto;min-width:0}
.sizes{display:flex;align-items:flex-end;gap:1.1rem;flex-wrap:wrap} .sizes figure{margin:0;display:grid;gap:.35rem;justify-items:center} .sizes figcaption{font-family:var(--mono);font-size:.7rem;color:var(--muted)}
.ground.paper .sizes figcaption{color:#5e645f}
table{border-collapse:collapse;font-size:.92rem;width:100%} td,th{text-align:left;padding:.4rem 1rem .4rem 0;border-bottom:1px solid var(--smoke);vertical-align:top} th{font-family:var(--sc);font-weight:500;letter-spacing:.04em;font-size:.8rem;color:var(--muted)}
.tblwrap{overflow-x:auto}
.topbar{background:var(--pitch);border-bottom:2px solid var(--vermilion);display:flex;align-items:center;gap:1.1rem;min-height:50px;padding:0 1.4rem;font-family:var(--ui)}
.topbar .crumbs{color:var(--veiled);font-size:1rem;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .topbar .crumbs b{color:var(--lit);font-weight:500} .topbar .crumbs i{color:var(--muted);font-style:normal;margin:0 .35rem}
.topbar .right{margin-left:auto;display:flex;gap:1rem;align-items:center;color:var(--muted);font-size:.95rem} .topbar .pill{border:1px solid var(--ash);border-radius:3px;padding:.1rem .5rem;color:var(--veiled)}
.frame{border:1px solid var(--ash);border-radius:4px;overflow:hidden} @media (max-width:640px){.topbar .right{display:none}}
.tabs{display:flex;align-items:flex-end;gap:.4rem;padding:.5rem .6rem 0;font:12px/1 system-ui,-apple-system,"Segoe UI",sans-serif;overflow:hidden}
.tabs .tab{display:flex;align-items:center;gap:.5rem;padding:.55rem .8rem;border-radius:8px 8px 0 0;min-width:0;white-space:nowrap;flex:0 1 auto;overflow:hidden} .tabs .tab span{overflow:hidden;text-overflow:ellipsis;min-width:0} .tabs .tab img,.tabs .tab svg{flex:none}
.tabs.light{background:#dee1e6;color:#3c4043} .tabs.light .tab.on{background:#fff} .tabs.light .tab.off{color:#5f6368}
.tabs.dark{background:#202124;color:#e8eaed} .tabs.dark .tab.on{background:#35363a} .tabs.dark .tab.off{color:#9aa0a6}
.avatars{display:flex;align-items:center;gap:1.4rem;flex-wrap:wrap} .avatar{border-radius:50%;overflow:hidden;display:block;flex:none}
.legend{display:grid;gap:.3rem;font-size:.9rem} .legend span{display:inline-block;width:.8em;height:.8em;border-radius:50%;margin-right:.4em;vertical-align:-.05em}
"""


def construction_figure(face: Face) -> str:
    spec = TIERS["xl"]
    c = 50
    g = []
    g.append(f'<circle cx="{c}" cy="{c}" r="{spec["point"]}" fill="none" stroke="{VERDIGRIS}" stroke-width=".35"/>')
    for i, (r, t, segs, _) in enumerate(spec["rings"]):
        g.append(f'<circle cx="{c}" cy="{c}" r="{r}" fill="none" stroke="{VERDIGRIS}" stroke-width=".35" stroke-dasharray="1 1.2"/>')
        a = BASE + i * GOLDEN
        x1, y1 = c + (r + t / 2 + 2.5) * math.cos(a), c + (r + t / 2 + 2.5) * math.sin(a)
        g.append(f'<line x1="{c}" y1="{c}" x2="{x1:.2f}" y2="{y1:.2f}" stroke="{OCHRE}" stroke-width=".35"/>')
        deg = round(360 / segs)
        lx, ly = c + (r + t / 2 + 5.5) * math.cos(a), c + (r + t / 2 + 5.5) * math.sin(a)
        g.append(f'<text x="{lx:.2f}" y="{ly:.2f}" font-size="3.4" fill="{OCHRE}" text-anchor="middle" dominant-baseline="middle" font-family="Chivo Mono,Menlo,monospace">{deg}°</text>')
    guides = "".join(g)
    body = mark_body("xl", PAPER, VERMILION)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-22 -12 144 126" style="width:min(100%,460px);height:auto" role="img" aria-label="construction of the mark">'
            f'<g opacity=".55">{body}</g>{guides}'
            f'<text x="50" y="-6" font-size="3" fill="{MUTED}" text-anchor="middle" font-family="Chivo Mono,Menlo,monospace">r 16 · 25.7 · 35.3 · 45 of 100 · weights 7.5 → 5.1</text>'
            f'<text x="50" y="109" font-size="3" fill="{MUTED}" text-anchor="middle" font-family="Chivo Mono,Menlo,monospace">openings turn 137.5° each ring · point ⌀{2 * spec["point"]:.1f} = the dot of the i</text></svg>')


def clear_space_figure(face: Face) -> str:
    S = 110.0
    x = face.x_height * S
    svg, w, h = lockup_h(face, S, PAPER, VERMILION, VERMILION, pad=x)
    inner = svg.split(">", 1)[1].rsplit("</svg>", 1)[0]
    D = face.ascender * S
    top = -(face.tittle_top + 0.03) * S
    W = w - 2 * x
    H = h - 2 * x
    guides = (f'<rect x="{-x:.1f}" y="{top - x:.1f}" width="{W + 2 * x:.1f}" height="{H + 2 * x:.1f}" fill="none" stroke="{VERDIGRIS}" stroke-width="1" stroke-dasharray="4 4"/>'
              f'<rect x="0" y="{top:.1f}" width="{W:.1f}" height="{H:.1f}" fill="none" stroke="{OCHRE}" stroke-width=".8" stroke-dasharray="2 3"/>'
              f'<rect x="{-x:.1f}" y="{top - x:.1f}" width="{x:.1f}" height="{x:.1f}" fill="{VERDIGRIS}" opacity=".35"/>'
              f'<rect x="{W:.1f}" y="{top + H:.1f}" width="{x:.1f}" height="{x:.1f}" fill="{VERDIGRIS}" opacity=".35"/>'
              f'<text x="{-x / 2:.1f}" y="{top - x / 2 + 4:.1f}" font-size="11" fill="{PAPER}" text-anchor="middle" font-family="Chivo Mono,Menlo,monospace">x</text>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-x - 6:.1f} {top - x - 6:.1f} {W + 2 * x + 12:.1f} {H + 2 * x + 12:.1f}" style="width:min(100%,560px);height:auto" role="img" aria-label="clear space">{inner}{guides}</svg>'


def page(face: Face, files: list[tuple[str, str]]) -> str:
    P = []
    P.append(f'<title>empireo logo</title><meta charset="utf-8"><meta name="claude:viewport-fit-sides" content="cover"><link rel="stylesheet" href="{FONTS_CSS}"><style>{CSS}</style><main class="wrap">')
    P.append('<header><h1>empireo · logo</h1><p class="read">The Empyrean rings beside the word in Michelangelus Bold. This page refines the direction chosen from the exploration: a construction instead of a random cut, the point sized to the type, four constructions for four size bands, the lockups, the colour rules, and the mark in the places it will live. All files are SVG under <span class="mono">design/brand/logo/</span>.</p></header>')

    # 1 · the mark
    P.append('<section><h2>The mark</h2><p class="read">Four rings around the point of light, each cut open once and the opening turned by the golden angle from ring to ring, so no two openings line up and the light seems to leave through a different gap on every sphere. The inner ring opens widest (a third of its turn), the outer least (a sixth). Between the openings the rings are cut by a gouge whose faces lean the same way. The red point has the diameter of the tittle of the i at lockup scale: the point of light and the dot of the i are the same mark.</p>'
             '<div class="grid two" style="margin-top:1.2rem">')
    P.append(f'<div class="card"><h3>Construction</h3><div class="ground pitch center">{construction_figure(face)}</div><div class="legend"><div><span style="background:{VERDIGRIS}"></span>centre lines of the rings and the point</div><div><span style="background:{OCHRE}"></span>where each opening faces, and its width</div></div></div>')
    P.append(f'<div class="card"><h3>On both grounds</h3><div class="ground pitch center">{mark_svg(200, PAPER, VERMILION, "xl")}</div><div class="ground paper center">{mark_svg(200, PITCH, VERMILION, "xl")}</div></div>')
    P.append('</div></section>')

    # 2 · what changed
    P.append('<section><h2>From the exploration to this</h2><p class="read">Left, the rings as explored: openings placed by a random seed, the point at 7.5 of 100. Centre, the construction above. Right, an open version with three heavier rings, the closest match to the Bold\'s weight; it loses a sphere and the four-ring rhythm, so the centre one is the mark.</p><div class="grid three" style="margin-top:1.2rem">')
    for title, note, make in (("Explored", "random openings, seed 21", lambda px: _explored(px, PAPER, VERMILION)),
                              ("Ordered <span class=\"pick\">· the mark</span>", "openings turn by 137.5°, point = tittle", lambda px: mark_svg(px, PAPER, VERMILION, "xl")),
                              ("Open", "three rings, weights 8.5 → 6.5", lambda px: mark_svg(px, PAPER, VERMILION, "xl", spec=OPEN))):
        P.append(f'<div class="card"><h3>{title}</h3><p class="muted small">{note}</p><div class="ground pitch center"><div class="sizes"><figure>{make(64)}<figcaption>64</figcaption></figure><figure>{make(160)}<figcaption>160</figcaption></figure></div></div>')
        S = 56
        D = face.ascender * S
        # lockup preview per variant, built inline
        spec = OPEN if title == "Open" else TIERS["xl"]
        body = (_explored(100, PAPER, VERMILION).split(">", 1)[1].rsplit("</svg>", 1)[0] if title == "Explored" else mark_body("xl", PAPER, VERMILION, spec))
        P.append(f'<div class="ground pitch"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {-(face.tittle_top + 0.03) * S:.1f} {D + 3 * face.stem * S + face.advance * S:.1f} {(face.tittle_top + face.descender + 0.06) * S:.1f}" style="width:min(100%,360px);height:auto">'
                 f'<g transform="translate(0,{-face.x_height / 2 * S - D / 2:.2f}) scale({D / 100:.4f})">{body}</g>{wordmark(face, S, VERMILION, x=D + 3 * face.stem * S)}</svg></div></div>')
    P.append('</div></section>')

    # 3 · sizes
    P.append('<section><h2>Four constructions, one mark</h2><p class="read">The rings cannot shrink: below 72px the gaps close. So the mark is drawn four times, each on its own grid, and the size decides which is used. Up to 20px one ring and the point; 21 to 40px two rings; 41 to 72px three; above that the full four. Each keeps the openings turning the same way, so the family reads as one.</p>')
    for ground, bg, ink in (("pitch", PITCH, PAPER), ("paper", PAPER, PITCH)):
        P.append(f'<div class="ground {ground}" style="margin-top:1rem"><div class="sizes">')
        for px in (16, 20, 24, 32, 40, 48, 64, 96, 160):
            P.append(f'<figure>{mark_svg(px, ink, VERMILION)}<figcaption>{px} · {tier_for(px).upper()}</figcaption></figure>')
        P.append('</div></div>')
    P.append('</section>')

    # 4 · wordmark
    P.append(f'<section><h2>Wordmark</h2><p class="read">Michelangelus Bold, the font\'s own spacing, converted to outlines. The tittle of the i is a separate path, so on light grounds it can take the red: the point of light again, inside the word. On the cover\'s black the whole word is red, as the mocks already commit.</p><div class="grid two" style="margin-top:1.2rem">')
    W, H = face.advance * 100, (face.tittle_top + face.descender + 0.06) * 100
    def wm(fill, tfill=None, max_px=480):
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {-(face.tittle_top + 0.03) * 100:.2f} {W:.2f} {H:.2f}" style="width:min(100%,{max_px}px);height:auto" role="img" aria-label="empireo">{wordmark(face, 100, fill, tfill)}</svg>'
    P.append(f'<div class="card"><h3>On black · vermilion</h3><div class="ground pitch">{wm(VERMILION)}</div></div>')
    P.append(f'<div class="card"><h3>On paper · pitch with the red tittle</h3><div class="ground paper">{wm(PITCH, VERMILION)}</div></div>')
    P.append(f'<div class="card"><h3>On black · paper with the red tittle</h3><p class="muted small">For places where the red is already spent (a red tab, a red button).</p><div class="ground pitch">{wm(PAPER, VERMILION)}</div></div>')
    P.append(f'<div class="card"><h3>On paper · pitch</h3><p class="muted small">One ink.</p><div class="ground paper">{wm(PITCH)}</div></div>')
    P.append('</div></section>')

    # 5 · lockups
    P.append(f'<section><h2>Lockups</h2><p class="read">Horizontal: the mark is as tall as the ascender and centred on the x-height, three stems away from the e. Stacked: the mark is 1.2 em wide, one x-height above the word. The mark\'s construction follows its rendered height, so the small lockups carry the M and S marks.</p><div class="grid two" style="margin-top:1.2rem">')
    P.append(f'<div class="card"><h3>Horizontal · on black</h3><div class="ground pitch">{fluid(lockup_h(face, 150, PAPER, VERMILION, VERMILION)[0], 520)}</div></div>')
    P.append(f'<div class="card"><h3>Horizontal · on paper</h3><div class="ground paper">{fluid(lockup_h(face, 150, PITCH, VERMILION, PITCH, VERMILION)[0], 520)}</div></div>')
    P.append(f'<div class="card"><h3>Stacked · on black</h3><div class="ground pitch center">{fluid(lockup_v(face, 110, PAPER, VERMILION, VERMILION)[0], 380)}</div></div>')
    P.append(f'<div class="card"><h3>Stacked · on paper</h3><div class="ground paper center">{fluid(lockup_v(face, 110, PITCH, VERMILION, PITCH, VERMILION)[0], 380)}</div></div>')
    P.append('</div>')
    P.append('<div class="grid two" style="margin-top:1.4rem">')
    P.append('<div class="card"><h3>Small lockups</h3><p class="muted small">Word at 48 (M mark) and 24 (S mark), at true size.</p><div class="ground pitch"><div class="sizes">'
             f'<figure>{lockup_h(face, 48, PAPER, VERMILION, VERMILION)[0]}<figcaption>48</figcaption></figure><figure>{lockup_h(face, 24, PAPER, VERMILION, VERMILION)[0]}<figcaption>24</figcaption></figure></div></div>'
             '<div class="ground paper"><div class="sizes">'
             f'<figure>{lockup_h(face, 48, PITCH, VERMILION, PITCH, VERMILION)[0]}<figcaption>48</figcaption></figure><figure>{lockup_h(face, 24, PITCH, VERMILION, PITCH, VERMILION)[0]}<figcaption>24</figcaption></figure></div></div></div>')
    P.append(f'<div class="card"><h3>Clear space</h3><p class="muted small">x = the x-height of the word. Nothing enters the band; the minimum width of the horizontal lockup is 120px, of the stacked 64px, of the mark alone 16px.</p><div class="ground pitch center">{clear_space_figure(face)}</div></div>')
    P.append('</div></section>')

    # 6 · colour
    P.append('<section><h2>Colour</h2><p class="read">Two inks and the point. On the cover\'s black the rings are paper and the point is vermilion; on paper the rings are black. In one ink the point takes the ink; it never disappears and it is never outlined. The red is never used as a ground behind the mark.</p><div class="ground pitch" style="margin-top:1rem"><div class="sizes">')
    for ink, accent, cap in ((PAPER, VERMILION, "paper + point"), (PAPER, PAPER, "paper"), (VERMILION, VERMILION, "vermilion")):
        P.append(f'<figure>{mark_svg(96, ink, accent, "xl")}<figcaption>{cap}</figcaption></figure>')
    P.append('</div></div><div class="ground paper"><div class="sizes">')
    for ink, accent, cap in ((PITCH, VERMILION, "pitch + point"), (PITCH, PITCH, "pitch"), (VERMILION, VERMILION, "vermilion")):
        P.append(f'<figure>{mark_svg(96, ink, accent, "xl")}<figcaption>{cap}</figcaption></figure>')
    P.append('</div></div></section>')

    # 7 · in place
    S_top = 24
    P.append('<section><h2>In place</h2><p class="read">The top bar of the mocks at 1440, the favicon in a light and a dark tab strip, the avatar, and the Open Graph card.</p>')
    P.append(f'<div class="frame" style="margin-top:1rem"><div class="topbar">{lockup_h(face, S_top, PAPER, VERMILION, VERMILION)[0]}<div class="crumbs"><b>alex</b><i>/</i>facultad<i>/</i><b>simulacion</b></div><div class="right"><span class="pill">latest ▾</span><span>Search</span><span>◯ alex</span></div></div></div>')
    fav16 = mark_svg(16, PAPER, VERMILION, "s", bg=PITCH, inset=0.875, radius=3)
    P.append('<div class="grid two" style="margin-top:1.2rem">')
    P.append(f'<div class="card"><h3>Favicon</h3><div class="frame"><div class="tabs light"><div class="tab on">{fav16}<span>alex / facultad / simulacion · empireo</span></div><div class="tab off">{fav16}<span>History · empireo</span></div></div>'
             f'<div class="tabs dark"><div class="tab on">{fav16}<span>alex / facultad / simulacion · empireo</span></div><div class="tab off">{fav16}<span>History · empireo</span></div></div></div>'
             f'<div class="ground pitch"><div class="sizes"><figure>{fav16}<figcaption>16</figcaption></figure><figure>{mark_svg(32, PAPER, VERMILION, "m", bg=PITCH, inset=0.8125, radius=5)}<figcaption>32</figcaption></figure><figure>{mark_svg(64, PAPER, VERMILION, "l", bg=PITCH, inset=0.75, radius=10)}<figcaption>64</figcaption></figure><figure>{mark_svg(180, PAPER, VERMILION, "xl", bg=PITCH, inset=0.7, radius=40)}<figcaption>180</figcaption></figure></div></div></div>')
    P.append('<div class="card"><h3>Avatar and card</h3><div class="ground pitch"><div class="avatars">')
    for px in (40, 80, 160):
        P.append(f'<svg class="avatar" width="{px}" height="{px}" viewBox="0 0 512 512">{mark_svg(512, PAPER, VERMILION, "xl", bg=PITCH, inset=0.62).split(">", 1)[1].rsplit("</svg>", 1)[0]}<circle cx="256" cy="256" r="252" fill="none" stroke="{ASH}" stroke-width="8"/></svg>')
    P.append('</div></div>')
    og = (OUT / "og-image.svg").read_text(encoding="utf-8").replace(' role="img"', ' style="width:100%;height:auto;display:block" role="img"', 1)
    P.append(f'<div class="frame">{og}</div></div>')
    P.append('</div></section>')

    # 8 · files
    P.append('<section><h2>Files</h2><p class="read">Everything is vector. The product renders its own PNG favicons from these at build time; no raster is kept in the repository.</p><div class="tblwrap"><table style="margin-top:.8rem"><tr><th>File</th><th>Use</th></tr>')
    for name, use in files:
        P.append(f'<tr><td class="mono">{name}</td><td>{use}</td></tr>')
    P.append('</table></div></section>')

    # 9 · type and licence
    P.append(f'<section><h2>Measured from the type</h2><div class="tblwrap"><table><tr><th>Michelangelus Bold</th><th>em</th><th>In the mark</th></tr>'
             f'<tr><td>x-height</td><td class="mono">{face.x_height:.3f}</td><td>centre line of the horizontal lockup; the unit of clear space</td></tr>'
             f'<tr><td>ascender (d)</td><td class="mono">{face.ascender:.3f}</td><td>height of the mark in the horizontal lockup</td></tr>'
             f'<tr><td>stem (i, at mid x-height)</td><td class="mono">{face.stem:.3f}</td><td>gap between mark and word = three stems</td></tr>'
             f'<tr><td>tittle of the i</td><td class="mono">{face.tittle:.3f}</td><td>diameter of the red point at lockup scale (⌀{2 * TIERS["xl"]["point"]:.1f} of 100 at a mark {face.ascender:.3f} em tall)</td></tr>'
             f'<tr><td>advance of "empireo"</td><td class="mono">{face.advance:.3f}</td><td>width of the word, font spacing, no tracking</td></tr></table></div>'
             '<p class="muted small" style="margin-top:1rem">Michelangelus 1.10 (Microsoft / studiogusto, 2026): install and use on your devices, no distribution or sublicensing, no publishing for others to copy. The wordmark is therefore shipped as outlines made on the author\'s machine; the TTFs stay out of the repository and the product never loads the font. A reading of the licence text, not legal advice; if the logo is registered as a trademark, confirm the outline use with the Fabbrica di San Pietro or Microsoft.</p></section>')
    P.append('</main>')
    return "".join(P)


def build() -> None:
    mich = Path(os.environ.get("MICHELANGELUS_DIR", ""))
    face = Face(mich / "Michelangelus-Bold.ttf")
    files = write_files(face)
    (ROOT / "index.html").write_text(page(face, files), encoding="utf-8")
    print(f"files: {len(files)} · stem {face.stem:.3f} em · tittle {face.tittle:.3f} em · ascender {face.ascender:.3f} em · page: {ROOT / 'index.html'}")


if __name__ == "__main__":
    build()
