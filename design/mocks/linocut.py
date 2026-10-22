"""Original linocut-style illustrations for empireo, authored as SVG.

Two inks on black, in the spirit of the Oktubre cover: paper white for the cut strokes, vermilion for one accent
per motif. Every edge is roughened by an SVG displacement filter so the shapes read as cut with a gouge, not drawn
with a pen. Nothing here reproduces the cover; the rings, the folio, the sun, the barque, the key and the flags are
drawn from scratch with a seeded generator, so a rebuild yields the same motif. One small motif per surface, in the
folio's margin; no hero plate.

Colours are CSS variables (`--paper`, `--vermilion`, `--pitch`) so the plates follow the page tokens.
"""

from __future__ import annotations

import math
import random

FILTER_ID = "gouge"


def filter_defs(seed: int = 7, scale: float = 2.2) -> str:
    """The cut-edge filter: low-frequency turbulence displacing every edge by a couple of pixels."""
    return (
        f'<defs><filter id="{FILTER_ID}" x="-5%" y="-5%" width="110%" height="110%">'
        f'<feTurbulence type="fractalNoise" baseFrequency="0.035 0.05" numOctaves="2" seed="{seed}" result="n"/>'
        f'<feDisplacementMap in="SourceGraphic" in2="n" scale="{scale}" xChannelSelector="R" yChannelSelector="G"/>'
        f"</filter></defs>"
    )


def _jitter(rng: random.Random, points: list[tuple[float, float]], amount: float, steps: int = 3) -> str:
    """A polygon path whose edges wobble like a knife cut: intermediate points pushed off the straight line."""
    out = []
    n = len(points)
    for i in range(n):
        x0, y0 = points[i]
        x1, y1 = points[(i + 1) % n]
        for s in range(steps):
            t = s / steps
            px = x0 + (x1 - x0) * t + rng.uniform(-amount, amount) * (0 if s == 0 else 1)
            py = y0 + (y1 - y0) * t + rng.uniform(-amount, amount) * (0 if s == 0 else 1)
            out.append(f"{px:.1f},{py:.1f}")
    return "M" + " L".join(out) + " Z"


def _stroke(rng: random.Random, x0: float, y0: float, x1: float, y1: float, width: float, color: str) -> str:
    """A single gouge stroke: a tapered sliver, thicker in the middle."""
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) or 1
    nx, ny = -dy / length, dx / length
    mx, my = (x0 + x1) / 2 + rng.uniform(-1, 1), (y0 + y1) / 2 + rng.uniform(-1, 1)
    w = width * rng.uniform(0.7, 1.3)
    pts = [(x0, y0), (mx + nx * w, my + ny * w), (x1, y1), (mx - nx * w * 0.6, my - ny * w * 0.6)]
    return f'<path d="{_jitter(rng, pts, 0.6, 2)}" fill="{color}"/>'


def flag(rng: random.Random, x: float, y: float, h: float, lean: float, color: str = "var(--vermilion)") -> str:
    """A flag on a pole: the cloth is a cut quadrilateral with a torn fly edge."""
    pole = _stroke(rng, x, y, x + lean * 0.25, y - h, 1.6, "var(--paper)")
    top = (x + lean * 0.25, y - h)
    cloth_w = h * rng.uniform(0.55, 0.8)
    fly = rng.uniform(0.35, 0.55)
    pts = [top, (top[0] + cloth_w, top[1] + h * 0.05), (top[0] + cloth_w * 0.9, top[1] + h * fly), (top[0] + lean * 0.1, top[1] + h * fly * 0.95)]
    cloth = f'<path d="{_jitter(rng, pts, 1.4, 3)}" fill="{color}"/>'
    # a cut highlight on the cloth, as a white sliver
    hl = _stroke(rng, top[0] + cloth_w * 0.15, top[1] + h * 0.12, top[0] + cloth_w * 0.7, top[1] + h * 0.2, 0.9, "var(--paper)")
    return pole + cloth + hl


def _plate(width: int, height: int, body: str, seed: int, label: str) -> str:
    return (
        f'<svg class="motif" viewBox="0 0 {width} {height}" role="img" aria-label="{label}" xmlns="http://www.w3.org/2000/svg">'
        f'{filter_defs(seed, 1.8)}<g filter="url(#{FILTER_ID})">{body}</g></svg>'
    )


def motif_rings(seed: int = 21) -> str:
    """Overview: Doré's rings of light as five concentric cut rings, broken where the gouge lifted; a red centre."""
    rng = random.Random(seed)
    w = h = 160
    cx, cy = 80, 80
    parts = []
    for i, r in enumerate((20, 33, 46, 59, 72)):
        thickness = 5.5 - i * 0.6
        # a ring is a run of thick arcs with one or two gaps, each arc a jittered band
        n = 3 + i
        gap_at = rng.randrange(n)
        for k in range(n):
            if k == gap_at:
                continue
            a0 = 2 * math.pi * k / n + rng.uniform(0.02, 0.08)
            a1 = 2 * math.pi * (k + 1) / n - rng.uniform(0.04, 0.12)
            steps = 7
            outer = [(cx + (r + thickness / 2) * math.cos(a0 + (a1 - a0) * j / steps), cy + (r + thickness / 2) * math.sin(a0 + (a1 - a0) * j / steps)) for j in range(steps + 1)]
            inner = [(cx + (r - thickness / 2) * math.cos(a1 - (a1 - a0) * j / steps), cy + (r - thickness / 2) * math.sin(a1 - (a1 - a0) * j / steps)) for j in range(steps + 1)]
            parts.append(f'<path d="{_jitter(rng, outer + inner, 1.0, 1)}" fill="var(--paper)"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="7" fill="var(--vermilion)"/>')
    return _plate(w, h, "".join(parts), seed, "Rings of light")


def motif_barque(seed: int = 5) -> str:
    """History: the barque, two figures standing, a red flag astern."""
    rng = random.Random(seed)
    w, h = 160, 160
    parts = []
    hull = [(18, 104), (142, 100), (128, 126), (34, 128)]
    parts.append(f'<path d="{_jitter(rng, hull, 1.5, 3)}" fill="var(--paper)"/>')
    # water as slivers
    for i in range(7):
        y = 134 + i * 4
        parts.append(_stroke(rng, 10 + rng.uniform(0, 30), y, 150 - rng.uniform(0, 30), y + rng.uniform(-2, 2), 1.1, "var(--paper)"))
    # two figures
    for x in (62, 86):
        parts.append(_stroke(rng, x, 102, x + rng.uniform(-2, 2), 58, 3.2, "var(--paper)"))
        parts.append(f'<circle cx="{x + rng.uniform(-1, 1):.1f}" cy="52" r="6.5" fill="var(--paper)"/>')
    parts.append(flag(rng, 118, 102, 62, -8))
    return _plate(w, h, "".join(parts), seed, "A barque with two figures")


def motif_key(seed: int = 9) -> str:
    """Trust and settings: a key, cut; its bit in red."""
    rng = random.Random(seed)
    w, h = 160, 160
    parts = []
    parts.append(f'<circle cx="52" cy="60" r="26" fill="none" stroke="var(--paper)" stroke-width="9"/>')
    parts.append(_stroke(rng, 72, 74, 134, 136, 4.5, "var(--paper)"))
    bit = [(118, 120), (134, 136), (124, 146), (112, 134)]
    parts.append(f'<path d="{_jitter(rng, bit, 1.2, 2)}" fill="var(--vermilion)"/>')
    bit2 = [(104, 106), (118, 120), (110, 128), (98, 116)]
    parts.append(f'<path d="{_jitter(rng, bit2, 1.2, 2)}" fill="var(--vermilion)"/>')
    return _plate(w, h, "".join(parts), seed, "A key")


def motif_flags(seed: int = 13) -> str:
    """Proposals and projects: three red flags."""
    rng = random.Random(seed)
    w, h = 160, 160
    parts = [flag(rng, 36, 146, 110, 10), flag(rng, 78, 150, 128, -14), flag(rng, 118, 148, 96, 18)]
    return _plate(w, h, "".join(parts), seed, "Three red flags")


def motif_folio(seed: int = 17) -> str:
    """Blocks and block: an open folio, cut, with a red initial."""
    rng = random.Random(seed)
    w, h = 160, 160
    parts = []
    left = [(16, 40), (78, 48), (78, 132), (16, 124)]
    right = [(82, 48), (144, 40), (144, 124), (82, 132)]
    parts.append(f'<path d="{_jitter(rng, left, 1.4, 3)}" fill="var(--paper)"/>')
    parts.append(f'<path d="{_jitter(rng, right, 1.4, 3)}" fill="var(--paper)"/>')
    # text lines as black slivers over the paper
    for page_x in (24, 90):
        for i in range(6):
            y = 60 + i * 11
            parts.append(_stroke(rng, page_x, y, page_x + 44 + rng.uniform(-8, 4), y + rng.uniform(-1, 1), 1.3, "var(--pitch)"))
    parts.append(f'<rect x="24" y="56" width="12" height="14" fill="var(--vermilion)"/>')
    return _plate(w, h, "".join(parts), seed, "An open folio")


def motif_sun(seed: int = 23) -> str:
    """Catalog: the sun, cut rays, a red core."""
    rng = random.Random(seed)
    w, h = 160, 160
    parts = []
    cx, cy = 80, 80
    for k in range(18):
        a = 2 * math.pi * k / 18 + rng.uniform(-0.08, 0.08)
        r0, r1 = 34, rng.uniform(60, 76)
        parts.append(_stroke(rng, cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a), 2.4, "var(--paper)"))
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="24" fill="var(--vermilion)"/>')
    return _plate(w, h, "".join(parts), seed, "A sun with cut rays")


MOTIFS = {
    "landing": None,
    "projects": motif_flags,
    "brain": motif_rings,
    "blocks": motif_folio,
    "block": motif_folio,
    "catalog": motif_sun,
    "history": motif_barque,
    "trust": motif_key,
    "proposal": motif_flags,
    "settings": motif_key,
}


if __name__ == "__main__":
    for name, fn in MOTIFS.items():
        if fn:
            print(name, len(fn()))
