# ADR-0011 — The second design system: a forge, drawn first, on Tailwind and shadcn/ui

## Context

The first interface was written straight into code in October 2026 and documented afterwards as "the glossed
page": a three-column folio in Alegreya, running heads named after the Comedy, one linocut per page, a rule that
nothing moves, and plain CSS with Tailwind ruled out.

Using it showed three problems. The names of the spheres (LUNA, STELLE FISSE, DITE …) made people stop to decode
where they were; the product is a forge and has to be read at a glance by someone who knows GitHub. A page that
never moves read as dead, not as calm: nothing answered a press, a load or a verdict arriving. And every
component was a one-off, so each new surface was designed again from nothing.

The redesign was done as static pages before any code, phase by phase, each one chosen by the author. Those pages
are in `design/v2/` (see its README) and they are the record of what was decided.

## Decision

1. **Layout: a forge.** A top bar, a brain header (where it lives, its name, who can see it, the tag being read,
   how to install it), line tabs, a content column and a metadata rail. The folio is retired.
2. **No names from the Comedy in the interface.** Every surface has a functional name (Overview, Modules,
   History …) and every error says what happened. The Comedy stays in the product's name, in the mark and in the
   art. This reverses the "literary voice" commitment of the first design.
3. **Type: Geist and Geist Mono**, one plain sans in sentence case for everything and its mono for digests and
   code, both open licences served with `next/font`. Alegreya and Michelangelus are retired. *Amended
   2026-12-18:* this first said Archivo in three voices (a condensed heavy display, a normal-width text, caps for
   labels) with Chivo Mono; in use the condensed titles and capital labels read as a poster, not a forge, and
   were replaced (see "Amendment" below).
4. **Mark: ten points** in a triangle, nine paper and one vermilion at the apex. As a loader the red point goes
   to the centre and each row becomes a ring around it. The palette is unchanged: it is the measured one.
5. **Art: Doré's rose (1868) and line engravings after Caravaggio**, as SVG in two inks. The rose is a part with
   states: full on the landing and the sign-in, a dashed layout where nothing is published, without its centre
   where an address leads nowhere, out of register where a read failed. The "no hero plate" rule is reversed:
   the landing has one, and it is lit by a fragment shader where WebGL is available.
6. **Motion exists and is spare.** Six durations and three curves as tokens; only transform, opacity and
   clip-path move; a verdict is stamped once, a list arrives once, a control answers a press. Everything is off
   under `prefers-reduced-motion`. The "Copied Rule" (nothing moves) is reversed.
7. **Stack: Tailwind v4 and shadcn/ui conventions.** Tailwind gives the reset and the theme; the tokens are CSS
   variables under shadcn's names (`--background`, `--primary`, `--border` …) plus empireo's own
   (`--verdict-ok|warn|bad`, `--brand`), mapped into `@theme` so utilities read the same values. Primitives live
   in `apps/web/components/ui` in shadcn's shape (cva variants, `cn`, Radix behind every overlay). This reverses
   the "plain CSS, no Tailwind" rule.
8. **The look lives in named classes, not in utility strings.** The stylesheets drawn in `design/v2` are carried
   into `apps/web/app/styles/` inside Tailwind's `components` layer, with the design's class names (`.btn`,
   `.stamp`, `.tbl`, `.forge` …). A component chooses among those classes; a utility may adjust one instance and
   wins by layer order.

## Consequences

- `design/v2` is the reference for how a screen should look; `apps/web/app/styles/tokens.css` is the reference
  for values. When they disagree the code is wrong or the design page is stale, and one of them is fixed in the
  same change.
- The design pages were drawn at two widths (1440 and 390). Everything between is the code's: gutters and the
  landing scale with the window (`styles/app.css`, `styles/landing.css`).
- One theme, dark. A light theme would be a second set of semantic values over the same primitives; nothing in
  the components names a primitive directly.
- The engravings after Caravaggio are cut from public-domain scans on Wikimedia Commons, each recorded in
  `design/v2/art/SOURCES.md` (the first Judith and Medusa came from screen captures and were redone on
  2026-12-18).
- New dependencies in `apps/web`: `tailwindcss`, `@tailwindcss/postcss`, `class-variance-authority`, `clsx`,
  `tailwind-merge`, `radix-ui`, `cmdk`.

## Amendment, 2026-12-18: a simpler surface

The structure above held; the surface did not. Condensed heavy titles, capital labels, red links and mixed badge
shapes made the forge feel like a poster. Without changing the layout, the palette or the mark:

- Type is Geist and Geist Mono in sentence case (decision 3, amended in place).
- Red is kept to three places: the engravings, the primary action and the current tab (plus the mark's apex and
  the focus ring). Links are paper white with an underline.
- Radii are 4, 6, 8 and 12 px; chips and verdict seals are pills.
- The name is written "Empireo", wordmark included, and the site lives at `empireo.studio`.
- The landing speaks to teams and their agents: "Host your knowledge", an invented example brain, the three ways
  to host and a pricing section. It shows no CLI command and links to no documentation for now.

`DESIGN.md` (a map of `.impeccable/design-full.md`) records the result.

## Rejected

- **Keeping plain CSS and hand-writing every overlay.** Focus traps, typeahead and dismissal are where
  hand-written dialogs and menus fail people; Radix has them right.
- **Rewriting the design as utility classes.** The design is forty screens of named parts that already exist as
  CSS; translating them into class strings would lose the names the components and the design pages share, for
  no gain a reader would see.
- **Figma as the source of truth.** Tried and dropped: the design was already HTML, and the file would have
  needed a paid plan to stay useful.
- **A light theme now.** Nobody asked for one and every screen would need a second review.
