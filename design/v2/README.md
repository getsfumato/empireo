# empireo design system, v2

The design system as static HTML, generated from the real `simulacion` brain in `../fixtures/simulacion/`. It
replaces the October mocks in `../mocks/` and the rules in the root `DESIGN.md`; `apps/web` is being moved to it.
Nothing here is product code: the app copies these pages, it does not import them.

Open any `.html` file in a browser. Each one is self-contained except for the two web fonts (Archivo and Chivo
Mono, from Google Fonts).

| Page | What it holds |
| --- | --- |
| `screens.html` | Every surface of the app at 1440 and 390: 20 sets, 61 screens |
| `components.html` | Base components and empireo's own, with every state |
| `brand.html` | The mark (ten points, one vermilion), lockups, favicon, app icon and the orbit loader |
| `landing.html` | Landing, the sheet of engravings and sign-in |
| `motion.html` | Motion tokens, each moment with a replay button, loaders, the landing shader |
| `identity.html` | The three type directions and the marks that were compared (Afiche and Diez were chosen) |
| `overview.html` | The two layout directions for the brain overview (B, the forge layout, was chosen) |

## Decisions the pages record

- Layout: the forge layout (brain header with verdicts, tabs, a metadata column), not the three-column folio.
- Type: Archivo for everything but code, Chivo Mono for code and digests.
- Mark: ten points in a triangle, nine paper and one vermilion at the apex. The loader is the same mark in orbit.
- Palette: unchanged from October (`#131313`, `#e7ebe4`, `#e52216`); verdigris and ochre only for verdicts.
- Names: no names from the Comedy in the interface. Surfaces carry what they are (Overview, Modules, History).
- Art: Doré's plate of the Empyrean as one vector, in bands that turn; three line engravings after Caravaggio.
  Inside the app the plate tells four states: empty, not found, unreadable, and the landing.
- Motion: tokens in `motion.css`. Enter with `--ease-out`, leave faster with `--ease-in`; only transform, opacity
  and clip-path; nothing loops but loaders and the plate; no bounce.
- Landing copy: "Brain as a service." Three verbs. It never says "model": it is knowledge that can be shared.

## Files

```
build.py        shared pieces: fixtures, icons, topbar, tabs, stamps, the brain header
screens.py      the screens page; more.py holds the second half of its surfaces
components.py   the components page
brand.py        the mark, the lockups and the orbit loader; writes brand/*.svg
landing.py      landing, engravings sheet, sign-in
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
- The wordmark is live text in Archivo, not outlines.
- Sign-up, the public page of a handle and the social image are not drawn.
