# Empireo design system, v2

The design system as static HTML, generated from the real `simulacion` brain in `../fixtures/simulacion/`. It
replaces the October mocks in `../mocks/` and the rules in the root `DESIGN.md`; `apps/web` is being moved to it.
Nothing here is product code: the app copies these pages, it does not import them.

Open any `.html` file in a browser. Each one is self-contained except for the two web fonts (Geist and Geist
Mono, from Google Fonts).

| Page | What it holds |
| --- | --- |
| `screens.html` | Every surface of the app at 1440 and 390: 20 sets, 61 screens |
| `components.html` | Base components and Empireo's own, with every state |
| `brand.html` | The mark (ten points, one vermilion), lockups, favicon, app icon and the orbit loader |
| `landing.html` | The landing as built (hero and example brain, three ways to host, pricing), the sheet of engravings and sign-in |
| `motion.html` | Motion tokens, each moment with a replay button, loaders, the landing shader |
| `identity.html` | The earlier type directions and the marks that were compared (the Diez mark was kept; the type was replaced by Geist on 2026-12-18) |
| `overview.html` | The two layout directions for the brain overview (B, the forge layout, was chosen) |

## Decisions the pages record

- Layout: the forge layout (brain header with verdicts, tabs, a metadata column), not the three-column folio.
- Type: Geist for everything but code, Geist Mono for code and digests. Sentence case; nothing condensed, no
  capitals for labels (2026-12-18).
- Mark: ten points in a triangle, nine paper and one vermilion at the apex. The loader is the same mark in orbit.
- Palette: unchanged from October (`#131313`, `#e7ebe4`, `#e52216`); verdigris and ochre only for verdicts.
- Names: no names from the Comedy in the interface. Surfaces carry what they are (Overview, Modules, History).
- Art: Doré's plate of the Empyrean as one vector, in bands that turn; three line engravings after Caravaggio.
  Inside the app the plate tells four states: empty, not found, unreadable, and the landing.
- Motion: tokens in `motion.css`. Enter with `--ease-out`, leave faster with `--ease-in`; only transform, opacity
  and clip-path; nothing loops but loaders and the plate; no bounce.
- Landing (2026-12-18): "Alojá tu conocimiento." for teams and their agents. An invented example brain under the
  hero, the three ways to host (Empireo keeps the brains, the runtime, or both) and a pricing section whose prices
  are placeholders until they are set. No commands, no link to documentation and no mention of the CLI by name.
  It never says "model": it is knowledge that can be shared.
- Name and domain: written **Empireo**, capital E, wordmark included; the domain is `empireo.studio`.

## Files

```
build.py        shared pieces: fixtures, icons, topbar, tabs, stamps, the brain header
screens.py      the screens page; more.py holds the second half of its surfaces
components.py   the components page
brand.py        the mark, the lockups and the orbit loader; writes brand/*.svg
landing.py      landing (copy read from apps/web/messages/es.json), engravings sheet, sign-in
motion.py       the motion page
plate.py        the Empyrean plate: markup, states, and the WebGL shader of the landing
art.py          traces the plate and cuts the engravings (numpy and ffmpeg); writes art/*.svg
identity.py     the type and mark comparison
*.css           overview.css (tokens, shell), type.css, ui.css, components.css, screens.css, brand.css,
                landing.css, plate.css, motion.css
art/            rose.svg, pair.svg, judith.svg, medusa.svg, wound.svg, and SOURCES.md
brand/          the mark as SVG files
```

Rebuild a page with `python3 design/v2/<page>.py` (`build.py` writes `overview.html`). `art.py` needs the scans
under `art/src/`, which are not in git: `art/SOURCES.md` says where each one comes from.

## Checking a page

The pages read a few URL parameters:

- `?only=<set id>` shows one set.
- `?t=<seconds>` freezes every animation at that time.
- `?check=1` writes `data-overflow` on `<html>`: the screen count, any element that overflows its screen, and the
  fonts that loaded.
- `?lamp=1` on the landing lights the pointer lamp of the shader in a still frame.

## Not done

- English is not drawn; the pages are in Spanish with protocol terms in English.
- The Judith and Medusa engravings come from screen captures. Redo them from Commons scans before production.
- The wordmark is live text in Geist, not outlines.
- `landing.html` draws the example panel on its first tab only; History and A block are in the app.
- Sign-up, the public page of a handle and the social image are not drawn.
