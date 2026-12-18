"""Prepare the landing's art from the public-domain scans in art/src/.

Run with `python3 -I art.py`. Writes into art/:
  rose.svg      Doré's plate as one vector path (light = ink), for use as a CSS mask
  pair.svg      the two standing figures as a silhouette cut from the plate itself
  rose.json     where the light sits and how big the rings are, as fractions of the plate
  judith.svg, medusa.svg, wound.svg
                paintings by Caravaggio redrawn as line engravings (see PLATES)

The scans are never parsed here: ffmpeg decodes them and hands over raw grey bytes.
"""

import json
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ART = HERE / "art"
DORE = ART / "src" / "paradiso-31" / "paradiso-canto-31.jpg"
TOMAS = ART / "src" / "santo-tomas" / "incredulity-of-saint-thomas.jpg"

# the plate inside the scan's paper margin, as fractions of the scan
CROP = {"w": 0.962, "h": 0.966, "x": 0.019, "y": 0.014}
WIDTH = 1000  # trace resolution; the hero shows the plate at about this size


def probe(src):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(src)],
        capture_output=True, text=True, check=True,
    ).stdout
    return tuple(int(n) for n in out.strip().split(","))


def grey(src, width, extra=""):
    iw, ih = probe(src)
    height = int(round(ih * CROP["h"] / (iw * CROP["w"]) * width / 2)) * 2
    chain = (
        f"crop=iw*{CROP['w']}:ih*{CROP['h']}:iw*{CROP['x']}:ih*{CROP['y']},"
        f"scale={width}:{height}:flags=lanczos{extra},format=gray"
    )
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(src), "-vf", chain, "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout
    return np.frombuffer(raw, np.uint8).reshape(height, width).astype(np.float32) / 255


# marching squares: corner bits tl=1 tr=2 br=4 bl=8; edges T R B L
SEGMENTS = {
    1: ("LT",), 2: ("TR",), 3: ("LR",), 4: ("RB",), 6: ("TB",), 7: ("LB",),
    8: ("LB",), 9: ("TB",), 11: ("RB",), 12: ("LR",), 13: ("TR",), 14: ("LT",),
}


def contours(field):
    """Closed iso-lines of `field` at zero, as lists of (x, y) with sub-pixel crossings."""
    f = np.pad(field, 1, constant_values=-1.0)
    h, w = f.shape
    inside = f > 0
    case = (
        inside[:-1, :-1].astype(np.uint8)
        | (inside[:-1, 1:].astype(np.uint8) << 1)
        | (inside[1:, 1:].astype(np.uint8) << 2)
        | (inside[1:, :-1].astype(np.uint8) << 3)
    )
    ys, xs = np.nonzero((case != 0) & (case != 15))
    links = {}

    def edge(kind, x, y):
        return (y * w + x) * 2 + kind  # kind 0: horizontal edge from (x, y); 1: vertical

    def join(a, b):
        links.setdefault(a, []).append(b)
        links.setdefault(b, []).append(a)

    for x, y in zip(xs.tolist(), ys.tolist()):
        c = int(case[y, x])
        e = {"T": edge(0, x, y), "B": edge(0, x, y + 1), "L": edge(1, x, y), "R": edge(1, x + 1, y)}
        if c in (5, 10):
            centre = (f[y, x] + f[y, x + 1] + f[y + 1, x] + f[y + 1, x + 1]) > 0
            if c == 5:
                pairs = ("TR", "LB") if centre else ("LT", "RB")
            else:
                pairs = ("LT", "RB") if centre else ("TR", "LB")
        else:
            pairs = SEGMENTS[c]
        for p in pairs:
            join(e[p[0]], e[p[1]])

    def point(k):
        kind, cell = k & 1, k >> 1
        y, x = divmod(cell, w)
        if kind == 0:
            a, b = f[y, x], f[y, x + 1]
            return (x + a / (a - b) - 1.0, y - 1.0)
        a, b = f[y, x], f[y + 1, x]
        return (x - 1.0, y + a / (a - b) - 1.0)

    seen = set()
    for start in links:
        if start in seen:
            continue
        loop, prev, cur = [], None, start
        while cur not in seen:
            seen.add(cur)
            loop.append(point(cur))
            nxt = [n for n in links[cur] if n != prev]
            if not nxt:
                break
            # a saddle edge can list a neighbour twice; take the first unseen one
            step = next((n for n in nxt if n not in seen), nxt[0])
            prev, cur = cur, step
        if len(loop) >= 3:
            yield loop


def area(loop):
    a = np.asarray(loop)
    x, y = a[:, 0], a[:, 1]
    return float(0.5 * (np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def simplify(loop, eps):
    """Ramer–Douglas–Peucker on a closed loop, split at its two farthest-apart points."""
    pts = np.asarray(loop)
    n = len(pts)
    if n < 6:
        return pts
    far = int(np.argmax(((pts - pts[0]) ** 2).sum(1)))
    keep = np.zeros(n, bool)
    keep[0] = keep[far] = True
    stack = [(0, far), (far, n)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        a, b = pts[i], pts[j % n]
        seg = pts[i + 1:j]
        d = b - a
        norm = float(np.hypot(*d))
        if norm == 0:
            dist = np.hypot(*(seg - a).T)
        else:
            dist = np.abs(d[0] * (seg[:, 1] - a[1]) - d[1] * (seg[:, 0] - a[0])) / norm
        k = int(np.argmax(dist))
        if dist[k] > eps:
            m = i + 1 + k
            keep[m] = True
            stack += [(i, m), (m, j)]
    return pts[keep]


def subpath(pts):
    """A closed, smooth subpath: quadratics through the edge midpoints, vertices as controls.

    Written in tenths of a pixel as relative moves, which is about half the bytes of absolute ones.
    """
    n = len(pts)
    if n < 3:
        return ""
    mid = np.rint((pts + np.roll(pts, -1, axis=0)) * 5).astype(int)  # midpoints, in tenths
    ctl = np.rint(pts * 10).astype(int)

    def num(v):
        s = f"{v / 10:g}"
        return s.replace("0.", ".", 1) if s.startswith(("0.", "-0.")) else s

    def run(values):
        out = ""
        for v in values:
            s = num(v)
            out += s if (not out or s.startswith("-")) else " " + s
        return out

    cur = mid[-1]
    out = ["M" + run(cur)]
    for i in range(n):
        out.append("q" + run([ctl[i][0] - cur[0], ctl[i][1] - cur[1], mid[i][0] - cur[0], mid[i][1] - cur[1]]))
        cur = mid[i]
    return "".join(out) + "z"


def trace(field, min_area, eps):
    parts, kept, dropped, points = [], 0, 0, 0
    for loop in contours(field):
        if abs(area(loop)) < min_area:
            dropped += 1
            continue
        pts = simplify(loop, eps)
        if len(pts) < 3:
            dropped += 1
            continue
        parts.append(subpath(pts))
        kept += 1
        points += len(pts)
    return "".join(parts), {"paths": kept, "dropped": dropped, "points": points}


def svg(path, w, h, fill):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
        f'<path fill="{fill}" fill-rule="evenodd" d="{path}"/></svg>\n'
    )


def rose():
    g = grey(DORE, WIDTH)
    local = grey(DORE, WIDTH, ",gblur=sigma=6.4")
    soft = grey(DORE, WIDTH, ",gblur=sigma=14")
    h, w = g.shape

    # the light: centroid of the brightest part of the smoothed plate, searched near the middle
    yy, xx = np.mgrid[0:h, 0:w]
    window = (np.abs(xx / w - 0.5) < 0.2) & (np.abs(yy / h - 0.45) < 0.2)
    hot = window & (soft >= np.quantile(soft[window], 0.995))
    cx, cy = float(xx[hot].mean()), float(yy[hot].mean())

    # ink where the plate is lighter than its surroundings; a floor keeps the dark sky clean,
    # and the plate dissolves toward its corners so it has no rectangle to sit in
    r = np.hypot(xx - cx, yy - cy) / w
    fade = np.clip((r - 0.44) / 0.22, 0, 1) ** 1.5
    # ...except under the figures, where the cloud they stand on stays, down to the plate's foot
    ground = np.exp(-(((xx - cx) / (0.3 * w)) ** 2)) * np.clip((yy / h - 0.7) / 0.08, 0, 1)
    foot = np.clip((yy / h - 0.915) / 0.07, 0, 1)
    edge = (xx < 0.03 * w) | (xx > 0.965 * w) | (yy < 0.02 * h)  # the plate's ruled border
    thr = np.maximum(0.5, 0.5 * local + 0.5 * 0.56 + 0.03) + 0.5 * fade * (1 - 0.9 * ground) + 0.5 * foot + edge
    path, stats = trace(g - thr, min_area=3.0, eps=0.55)
    (ART / "rose.svg").write_text(svg(path, w, h, "#e7ebe4"))

    # the two figures: the darkest mass standing in front of the lowest ring
    blur = grey(DORE, WIDTH, ",gblur=sigma=2.2")
    box = (xx / w > 0.455) & (xx / w < 0.545) & (yy / h > 0.675) & (yy / h < 0.86)
    dark = np.where(box, 0.27 - blur, -1.0)
    loops = sorted(contours(dark), key=lambda lp: -abs(area(lp)))
    pair = simplify(loops[0], 0.5)
    (ART / "pair.svg").write_text(svg(subpath(pair), w, h, "#131313"))
    ys = [p[1] for p in loops[0]]

    meta = {
        "width": w, "height": h, "cx": round(cx / w, 4), "cy": round(cy / h, 4),
        "pair_top": round(float(min(ys)) / h, 4), "pair_bottom": round(float(max(ys)) / h, 4),
        "pair_area": round(abs(area(loops[0]))), **stats,
        "bytes": (ART / "rose.svg").stat().st_size,
    }
    (ART / "rose.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


JUDITH = ART / "src" / "judith" / "judith-beheading-holofernes.jpg"
MEDUSA = ART / "src" / "medusa" / "medusa-uffizi.jpg"
PAPER, RED = "#e7ebe4", "#e52216"
# Paintings turned into line engravings. `levels` is the tone range that carries ink (the painting's dark ground
# carries none), `angle` the direction of the first set of lines, `red` how much redder than green or blue a
# pixel must be to be cut in the second ink (None: one ink).
PLATES = {
    # Judith's head and shoulders, and the shield without its frame: crops of the Commons scans (see SOURCES.md)
    "judith": {"src": JUDITH, "levels": (0.07, 0.86), "angle": -34, "crop": (0.65, 0.1, 0.19, 0.354)},
    "medusa": {"src": MEDUSA, "levels": (0.2, 0.78), "gamma": 1.2, "angle": 30, "crop": (0.02, 0.012, 0.96, 0.97)},
    # the two hands at the wound: a crop of the painting, as fractions x, y, w, h
    "wound": {"src": TOMAS, "levels": (0.24, 0.97), "gamma": 1.6, "angle": -28, "crop": (0.13, 0.4, 0.27, 0.365)},
}


def frames(src, width, extra="", crop=None):
    """A scan, or a crop of it, as float RGB at `width`, decoded by ffmpeg."""
    iw, ih = probe(src)
    cut = ""
    if crop:
        x, y, cw, ch = crop
        cut = f"crop={int(iw * cw)}:{int(ih * ch)}:{int(iw * x)}:{int(ih * y)},"
        iw, ih = int(iw * cw), int(ih * ch)
    height = int(round(ih / iw * width / 2)) * 2
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(src), "-vf", f"{cut}scale={width}:{height}:flags=lanczos{extra},format=rgb24", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout
    return np.frombuffer(raw, np.uint8).reshape(height, width, 3).astype(np.float32) / 255


def engrave(name, src, levels, angle, red=None, gamma=0.9, crop=None, width=800, period=8.0, bend=2.6):
    """A painting as an engraving: lines whose width follows the light, bent by the form, crossed in the highlights.

    Light is ink, as in the rose. The plate dissolves in an oval, the way engraved portraits are vignetted.
    """
    tone = frames(src, width, ",gblur=sigma=1.6", crop)
    form = frames(src, width, ",gblur=sigma=16", crop).mean(axis=2)
    lum = tone @ np.array([0.299, 0.587, 0.114], np.float32)
    h, w = lum.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    lo, hi = levels
    t = np.clip((lum - lo) / (hi - lo), 0, 1) ** gamma
    d = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
    t = t * (1 - np.clip((d - 0.74) / 0.26, 0, 1) ** 1.5)

    def screen(theta, push):
        a = np.deg2rad(theta)
        u = xx * np.cos(a) + yy * np.sin(a) + push * period * form
        return 0.5 - 0.5 * np.cos(2 * np.pi * u / period)

    lines = np.maximum((t - 0.07) - screen(angle, bend), (t - 0.6) / 0.4 * 0.8 - screen(angle + 70, -0.6 * bend))
    if red is None:
        body, stats = trace(lines, min_area=1.2, eps=0.4)
        second = ""
    else:
        soft = frames(src, width, ",gblur=sigma=3", crop)
        warm = soft[..., 0] - np.maximum(soft[..., 1], soft[..., 2]) - red
        body, stats = trace(np.minimum(lines, -warm), min_area=1.2, eps=0.4)
        second, more = trace(np.minimum(lines, warm), min_area=1.2, eps=0.4)
        stats = {k: stats[k] + more[k] for k in stats}
        second = f'<path fill="{RED}" fill-rule="evenodd" d="{second}"/>'
    out = ART / f"{name}.svg"
    out.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
        f'<path fill="{PAPER}" fill-rule="evenodd" d="{body}"/>{second}</svg>\n'
    )
    return {"name": name, "width": w, "height": h, **stats, "bytes": out.stat().st_size}


if __name__ == "__main__":
    print(rose())
    for plate, opts in PLATES.items():
        print(engrave(plate, **opts))
