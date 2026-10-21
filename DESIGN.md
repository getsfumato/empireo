---
name: empireo
description: A brain shown as a glossed page — evidence at the centre, provenance and signatures in a smaller hand around it, two verdict stamps that never fuse.
colors:
  pitch: "#14100d"
  soot: "#1b1714"
  smoke: "#25211d"
  ash: "#383430"
  cinder: "#4f4b46"
  lit: "#f1e3d2"
  veiled: "#bcaf9e"
  muted: "#9a8f83"
  faint: "#8a8075"
  vermilion: "#e32418"
  vermilion-lit: "#f4543e"
  vermilion-pale: "#ffb2a3"
  robe: "#ba2619"
  dried-blood: "#7b1b16"
  robe-ink: "#fff7f0"
  verdigris: "#7d9177"
  verdigris-lit: "#a2b69b"
  verdigris-dim: "#5a6d55"
  sphere: "#2d3f29"
  ochre: "#ae8554"
  ochre-lit: "#c99e6c"
  ochre-ground: "#2e2518"
typography:
  display:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "clamp(3rem, 8vw, 5.6rem)"
    fontWeight: 700
    lineHeight: 0.95
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "clamp(1.6rem, 2.6vw, 2.1rem)"
    fontWeight: 500
    lineHeight: 1.15
  title:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "1.45rem"
    fontWeight: 500
    lineHeight: 1.15
  title-sc:
    fontFamily: "Alegreya SC, Alegreya, Georgia, serif"
    fontSize: "1.05rem"
    fontWeight: 500
    lineHeight: 1.3
    letterSpacing: "0.04em"
  read:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "1.05rem"
    fontWeight: 400
    lineHeight: 1.55
  epigraph:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "0.95rem"
    fontWeight: 400
    lineHeight: 1.4
    fontVariation: "italic"
  body:
    fontFamily: "Alegreya Sans, Gill Sans, Segoe UI, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  gloss:
    fontFamily: "Alegreya Sans, Gill Sans, Segoe UI, system-ui, sans-serif"
    fontSize: "0.92rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Alegreya SC, Alegreya, Georgia, serif"
    fontSize: "0.76rem"
    fontWeight: 400
    letterSpacing: "0.04em"
  seal:
    fontFamily: "Alegreya SC, Alegreya, Georgia, serif"
    fontSize: "1.1rem"
    fontWeight: 400
    lineHeight: 1
    letterSpacing: "0.04em"
  digest:
    fontFamily: "Chivo Mono, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "0.82rem"
    fontWeight: 400
    letterSpacing: "0.01em"
  command:
    fontFamily: "Chivo Mono, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "0.78rem"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  focus: "2px"
  chip-corner: "3px"
  control: "4px"
  card: "6px"
  pill: "999px"
  round: "50%"
spacing:
  hair: "0.35rem"
  xs: "0.6rem"
  sm: "0.8rem"
  md: "1.1rem"
  lg: "1.6rem"
  column: "2.2rem"
  gutter: "max(16px, env(safe-area-inset-left, 0px))"
components:
  button:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.control}"
    padding: "0.55rem 0.9rem"
  button-hover:
    backgroundColor: "{colors.smoke}"
    textColor: "{colors.lit}"
  button-primary:
    backgroundColor: "{colors.robe}"
    textColor: "{colors.robe-ink}"
    rounded: "{rounded.control}"
    padding: "0.55rem 0.9rem"
  button-primary-hover:
    backgroundColor: "{colors.robe}"
    textColor: "{colors.robe-ink}"
  button-sm:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.control}"
    padding: "0.35rem 0.6rem"
  chip:
    backgroundColor: "transparent"
    textColor: "{colors.veiled}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.5rem"
  chip-ok:
    backgroundColor: "{colors.sphere}"
    textColor: "{colors.verdigris-lit}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.5rem"
  chip-warn:
    backgroundColor: "{colors.ochre-ground}"
    textColor: "{colors.ochre-lit}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.5rem"
  chip-bad:
    backgroundColor: "{colors.dried-blood}"
    textColor: "{colors.vermilion-pale}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.5rem"
  stamp-seal-ok:
    backgroundColor: "transparent"
    textColor: "{colors.verdigris-lit}"
    typography: "{typography.seal}"
    rounded: "{rounded.chip-corner}"
    padding: "0.4rem 0.75rem 0.35rem"
  stamp-seal-warn:
    backgroundColor: "transparent"
    textColor: "{colors.ochre-lit}"
    typography: "{typography.seal}"
    rounded: "{rounded.chip-corner}"
    padding: "0.4rem 0.75rem 0.35rem"
  stamp-seal-bad:
    backgroundColor: "transparent"
    textColor: "{colors.vermilion-pale}"
    typography: "{typography.seal}"
    rounded: "{rounded.chip-corner}"
    padding: "0.4rem 0.75rem 0.35rem"
  search:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.control}"
    padding: "0.3rem 0.6rem"
    width: "14rem"
  select:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.control}"
    padding: "0.28rem 0.5rem"
  input:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.control}"
    padding: "0.5rem 0.6rem"
  command-row:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    typography: "{typography.command}"
    rounded: "{rounded.control}"
    padding: "0.55rem 0.7rem"
  tab:
    backgroundColor: "transparent"
    textColor: "{colors.veiled}"
    padding: "0.7rem 0.7rem 0.6rem"
  tab-active:
    backgroundColor: "transparent"
    textColor: "{colors.lit}"
  tab-count:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.muted}"
    rounded: "{rounded.pill}"
    padding: "0 0.4rem"
  notice:
    backgroundColor: "{colors.ochre-ground}"
    textColor: "{colors.ochre-lit}"
    rounded: "{rounded.control}"
    padding: "0.6rem 0.8rem"
  signin-card:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.veiled}"
    rounded: "{rounded.card}"
    padding: "1.3rem"
    width: "24rem"
  avatar:
    backgroundColor: "{colors.sphere}"
    textColor: "{colors.lit}"
    rounded: "{rounded.round}"
    size: "26px"
  top-bar:
    backgroundColor: "color-mix(in srgb, #14100d 92%, transparent)"
    textColor: "{colors.veiled}"
    height: "50px"
---

# Design System: empireo

## Overview

**Creative North Star: "The Glossed Page"** (la página glosada)

A brain is shown the way a mediaeval text is shown: the evidence sits in the centre
column, and everything derived from it, and everyone who wrote or signed it, is
written around it in a smaller hand. The page is a folio with three columns — a
left margin that carries a running head and one verse, the text, and a gloss column
on the right where the trust root, the last commits, the tags and the pull command
live. On a block page the apparatus is literal: the statement in the text, its
provenance records and citations in the gloss. The forge default this refuses is a
file list with one green "verified" check.

The look is a black cloth binding with parchment ink. Grounds are warm near-blacks
whose red channel sits above their blue; language descends through four parchment
tiers; the one accent is the rubricator's vermilion, rationed to a single primary
action per view, links, the running head's sphere name and the dotted *i* of the
wordmark. Two further hues exist only to pronounce verdicts: verdigris for what is
intact or authorized, ochre for what is unsigned, attributable or pending. They are
never mixed into one badge. Every colour was measured by k-means in CIELab from
three pictures and then shifted only in L for UI tints; nothing was chosen by taste.

The voice is literary — each surface carries a running head naming a sphere or canto
of the Comedy and a one-verse epigraph in the margin — but every protocol word
(snapshot, trust root, scope, canonical, attributable, composition, Merkle root)
stays untranslated and exact in both UI languages, English and Spanish. Depth is
flat: hairlines and tonal layering, no shadows. Motion is one state change (Copied)
and 160ms eases. The Doré rings behind the running head are an authored SVG, never a
colour.

**Key Characteristics:**

- Three-column folio: margin, text, gloss; evidence centred, apparatus around it.
- Warm pitch ground with four parchment text tiers; no neutral grey, no cool black.
- Vermilion is ink, not paint: one primary action per view, links, the running-head mark, the wordmark's *i*.
- Two verdict hues, verdigris and ochre, used for verdicts only and never fused.
- Four faces with one job each: Alegreya reads, Alegreya SC labels, Alegreya Sans operates, Chivo Mono digests.
- Running head and epigraph in the left margin; no kicker or eyebrow above any heading.
- Flat depth: hairlines, left rules and tonal steps; no box-shadow anywhere.
- Every hex on screen is measured and listed here with its origin.

## Colors

Three pictures, measured not chosen: Delacroix's *La Barque de Dante* for the
parchment, the *Oktubre* cover for the black and the vermilion, Domenico di
Michelino's *Dante and the Comedy* for the robe red, the verdigris spheres and the
ochre walls. UI tints move only L in Lab with a and b fixed.

### Primary

- **Vermilion** (`#e32418`): the rubricator's ink, measured from the *Oktubre* title
  band (13.5% of the cover). The active tab's underline, the focus ring, the head
  dot on the history rail. Never a panel, never a large fill.
- **Vermilion Lit** (`#f4543e`): Vermilion raised in L for text on the ground —
  links, the wordmark's *i*, the sphere name in the running head, a hovered title in
  a table, and the border of a hovered primary button.
- **Vermilion Pale** (`#ffb2a3`): ink for text that sits on Dried Blood — the bad
  chip and the bad stamp seal.
- **Robe** (`#ba2619`): Dante's robe in Michelino. The primary button ground and the
  bad chip's border. Hover keeps Robe and brightens the border to Vermilion Lit.
- **Dried Blood** (`#7b1b16`): the bad-verdict ground and the text selection ground.
- **Robe Ink** (`#fff7f0`): the primary button's label. The one value in the system
  not taken from a picture: Lit pushed nearer white so the label holds on Robe. It
  appears nowhere else.

### Secondary (verdict: intact, authorized, validated)

- **Verdigris** (`#7d9177`): the spheres of Michelino's heaven. The base hue; in the
  mocks it is reached through its tints rather than used flat.
- **Verdigris Lit** (`#a2b69b`): the ok chip's and ok stamp's text.
- **Verdigris Dim** (`#5a6d55`): the ok chip's border.
- **Sphere** (`#2d3f29`): the ok chip's ground and the avatar's ground.

### Tertiary (verdict: unsigned, attributable, pending_review)

- **Ochre** (`#ae8554`): the robe's trim and Florence's walls. The warn chip's and
  the notice's border.
- **Ochre Lit** (`#c99e6c`): the warn chip's and warn stamp's text, the notice's
  text, the governance dot's border on the history rail, the type label on a
  provenance record.
- **Ochre Ground** (`#2e2518`): the warn chip's and the notice's ground.

### Neutral

Grounds, warm — the *Oktubre* black (`#141313`) warmed by Michelino's umber
(`#261c13`):

- **Pitch** (`#14100d`): the page, and the ring of the rail's idle dots.
- **Soot** (`#1b1714`): panels and inputs — search, select, form fields, command
  rows, buttons at rest, the tab count pill, the citation box, raw JSON, the
  sign-in card, a project's header strip, a selected catalog class.
- **Smoke** (`#25211d`): a hovered button, and the lighter row rule inside tables,
  the rail, lists and the landing facts.
- **Ash** (`#383430`): the hairline — the rule under the top bar and tabs, around
  controls, above each gloss section, the left rule on a record or source view.
- **Cinder** (`#4f4b46`): the strong line — a hovered button's border.

Parchment text — Delacroix's flesh/parchment (`#cfb488`) and the *Oktubre* paper
white (`#e2e6df`); Muted and Faint lifted to L60 and L54 so they hold 4.5:1 on Soot:

- **Lit** (`#f1e3d2`): headings, the wordmark, titles in tables, digests' short
  prefix, input text, button labels. The Doré rings are stroked in Lit at 4–28%.
- **Veiled** (`#bcaf9e`): body text, reading text, digests, tabs at rest, the plain
  chip.
- **Muted** (`#9a8f83`): labels, running heads, epigraphs, table headers, metadata,
  gloss terms, the stamp's reason.
- **Faint** (`#8a8075`): the quietest voice — breadcrumb separators, the epigraph's
  attribution, marginal links, the "or" between sign-in options, keyboard hints.

### Named Rules

**The Rationed Light Rule.** Vermilion appears on one primary action per view, on
links, on the running head's sphere name and on the wordmark's *i*. It is never a
panel, a section ground or a large fill. If a vermilion region reads as a shape it
is wrong.

**The Two Verdicts Rule.** Integrity and authenticity are two stamps, two reasons,
two colours. They never fuse into one badge or one colour, and verdigris and ochre
are verdict colours only: they never decorate, never mark a category, never
indicate a state that is not a verdict.

**The Measured Only Rule.** No hex appears in the UI that is not listed in this file
with its origin. Robe Ink is the one legibility exception and it is listed as such.

**The Warm Ground Rule.** Every dark value has more red than blue. A neutral grey or
a cool black is an identity break.

## Typography

**Display / Reading Font:** Alegreya (with Iowan Old Style, Palatino Linotype, Georgia, serif)
**Label Font:** Alegreya SC (with Alegreya, Georgia, serif)
**Chrome Font:** Alegreya Sans (with Gill Sans, Segoe UI, system-ui, sans-serif)
**Mono Font:** Chivo Mono (with SFMono-Regular, Menlo, Consolas, monospace)

All four load from Google Fonts: Alegreya 400/500/700 and italic 400/500, Alegreya
SC 400/500/700, Alegreya Sans 400/500/700 and italic 400, Chivo Mono 400/500.

**Character:** One family, three cuts, and a machine voice. Alegreya is the text of
the book; its small caps are the apparatus — running heads, table headers, labels,
stamps and chips all set in the same `.04em`-tracked small-cap voice; its sans is
the chrome that operates the page without pretending to be the page. Chivo Mono is
reserved for anything the protocol produced: digests, commands, counts, tabular
numbers.

### Hierarchy

- **Display** (Alegreya 700, `clamp(3rem, 8vw, 5.6rem)`, line-height .95,
  `-.01em`): the landing wordmark only, with the *i* in Vermilion Lit.
- **Headline** (Alegreya 500, `clamp(1.6rem, 2.6vw, 2.1rem)`, 1.15, `text-wrap:
  balance`): the page's `h1` — the brain name, the module name, a block title.
- **Title** (Alegreya 500, `1.45rem`, 1.15): plain `h2`; the project name on the
  dashboard sits at `1.15rem`.
- **Title, small caps** (Alegreya SC 500, `1.05rem`, 1.3, `.04em`): `h2.sc`, the
  heading of every gloss section and every apparatus block; `h3` is the same voice
  at `1rem`.
- **Read** (Alegreya 400, `1.05rem`, 1.55, max `66ch`): descriptions, statements,
  the source view (`.98rem`). The landing tagline is Read raised to `1.25rem` in Lit.
- **Epigraph** (Alegreya italic 400, `.95rem`, 1.4, Muted, max `11rem` in the
  margin): the one verse per surface, and the stamp's reason beside its seal.
- **Body** (Alegreya Sans 400, `16px`, 1.5, Veiled): everything the page operates
  with — tabs, crumbs, buttons (500, `.92rem`), inputs (`.95rem`), gloss column
  (`.92rem`), metadata (`.92rem`), table cells (`.9rem`), details (`.85rem`).
- **Label** (Alegreya SC 400, `.76rem`, `.04em`, Muted or Faint): running heads,
  table headers, chips, form labels, gloss terms, the entry number, the stamp's key,
  the citation icon, the language switch (`.8rem`), details summaries (`.78rem`).
  Small caps are the case; nothing is uppercased by CSS.
- **Seal** (Alegreya SC, `1.1rem`, line-height 1, `.04em`): the verdict word inside
  a stamp.
- **Digest** (Chivo Mono 400, `.82rem`, `.01em`, Veiled; the short prefix Lit 500):
  every hash, fingerprint and block id. Inline `code`/`kbd` sit at `.88em`.
- **Command** (Chivo Mono, `.78rem`, 1.5, Lit): the pull, login and merge commands
  in a command row; raw JSON at `.75rem`; tab counts and catalog counts at
  `.76rem`/`.8rem`.

### Named Rules

**The One Job Rule.** Alegreya reads, Alegreya SC labels, Alegreya Sans operates,
Chivo Mono digests. A heading is never set in the sans; a button is never set in
the serif; a digest is never set in anything but the mono.

**The Running Head, Not Eyebrow Rule.** The sphere and canto line lives in the left
margin as a book's running head (small caps, Muted, the sphere name in Vermilion
Lit). No kicker, eyebrow or category label is placed above a heading in the text
column.

**The Protocol Words Rule.** Protocol terms stay in their exact English form in both
languages: snapshot, trust root, scope, canonical, attributable, composition, Merkle
root, head, block id. The tabs keep their technical names; only the running head
speaks Dante.

## Layout

**The folio.** `main.folio` is a three-column grid — `11rem` margin, `minmax(0,
1fr)` text, `19rem` gloss — with a `2.2rem` column gap, `max-width: 1400px`,
centred, padded `1.6rem` top, the gutter at the sides and `4rem` at the foot. The
text column is itself a grid with `1.6rem` row gap; the gloss column a grid with
`1.5rem` row gap at `.92rem`. `.folio.two` and `.folio.wide` drop the gloss and keep
the margin. The landing uses its own two-column grid (`1.2fr` / `.8fr`, `3rem` gap)
with the sign-in card right-aligned at `24rem`.

**The margin** holds the running head (small caps, `.76rem`, the Doré rings
absolutely positioned behind it at `10rem` square, `-3.4rem` left and `-3.2rem` up,
50% opacity), then the epigraph at `.8rem` below, then marginal links at `1.6rem`
below in Faint.

**The gloss** is a stack of sections, each ruled above with a hairline and padded
`.8rem`; inside, `dl` lists set terms in Label beside values on a two-column
`auto 1fr` grid with `.25rem .8rem` gaps.

**Chrome.** A sticky top bar (`min-height: 50px`, Pitch at 92% over a `6px` blur,
hairline below) holds the wordmark, the crumbs with their tag select, a spacer, the
search, the language switch and the avatar, spaced `1.1rem`. The tab row sits
directly under it: `.7rem .7rem .6rem` padding, `.25rem` gap, horizontally
scrollable with the scrollbar hidden, hairline below.

**Spacing rhythm.** Observed steps: `.35rem` (inside a line), `.6rem` (between
controls, after a gloss paragraph), `.8rem` (section padding, rail rows), `1.1rem`
(top-bar items, table cell gaps), `1.6rem` (between text blocks), `2.2rem` (between
columns). Gutter is `max(16px, safe-area-inset-left)`.

**Collapse ladder.**

| Below | What changes |
| --- | --- |
| `980px` | the folio becomes one column; the margin turns into a wrapping row (running head beside the epigraph) with the marginal links hidden; the landing stacks and its rings disappear; the sign-in card stretches; brain rows collapse to name and actions with the digest on its own line |
| `640px` | the search leaves the top bar; the tag select leaves the crumbs; crumbs truncate at `5.5rem` each; the language switch shows its two-letter abbreviation; the stamps stack; the wide title cell narrows to `14rem` |

### Named Rules

**The Folio Rule.** Every brain surface is a folio: margin, text, gloss. New
surfaces take the grid as given and decide only whether the gloss column is present
(`.folio.two`) — they do not invent a fourth column or a card grid.

**The Gloss Is Smaller Rule.** Everything in the gloss column is set one step
quieter than the text column (`.92rem`, headings in small caps, terms in Label).
The apparatus never competes with the text.

## Elevation & Depth

Flat. There is no `box-shadow` anywhere in the system. Depth is conveyed by
tonal steps on one warm ramp — Pitch for the page, Soot for anything that is a
surface or a control, Smoke for a hovered control or a quiet row rule, Ash for the
hairline, Cinder for a strong line — and by a single left rule on a record, a
citation or a source view. The top bar floats by being Pitch at 92% over a `6px`
backdrop blur, not by a shadow. A hovered table row tints to Soot at 60%.

### Named Rules

**The Hairline Rule.** Structure is drawn with `1px solid` Ash (`--rule`) and
`1px solid` Smoke for inner rows. Four hairlines make a card, and the system has
exactly two cards (sign-in, project) and one framed citation.

**The Flat Binding Rule.** If an element needs to feel raised, give it the next
tonal step up (Soot, then Smoke), never a shadow.

## Shapes

Tight corners on everything that is a control and softer corners on the two
cards: `3px` on the stamp seal, keyboard hint and swatches; `4px` on buttons,
inputs, search, select, command rows, the citation box, raw JSON and a selected
catalog class; `6px` on the sign-in card and the project container; `999px` pills
for chips and tab counts; `50%` for the avatar and the rail dots. The focus ring is
`1.5px solid` Vermilion at `3px` offset with a `2px` radius.

Stamps are outlines, not fills: a `1.5px` border in `currentColor` around the
verdict word, so the colour reads as ink on parchment rather than a painted badge.
Chips are the opposite — a tinted ground with a border one step stronger than the
ground — and are the only tinted fills in the system, all of them verdict or kind
markers. Records, citations and the source view are marked off by a single `1px`
left rule in Ash. The Doré rings are twelve concentric circles (radii 6 to 76 in a
160 viewbox, step 7) stroked in Lit with opacity falling from `.28` to `.04`
outward.

### Named Rules

**The One Edge Rule.** A record, a citation or a quoted source is marked by one left
rule, never by a box.

**The Outline Verdict Rule.** The verdict stamp is an outline in the verdict colour
with its reason beside it in italic; it is never a filled badge, and never a check
icon alone.

## Components

### The Running Head and Epigraph (signature)

The left margin of every folio. The running head is Label in Muted with the sphere
name on its own line in Vermilion Lit 500 (`PARADISO · XXX` / **EMPIREO**); behind
it the Doré rings, authored SVG at `10rem` and 50% opacity, pointer-events off. The
epigraph is one verse of the Comedy in Alegreya italic `.95rem` Muted, line breaks
preserved, with "Dante" or the canto reference as a Label-voice line below in Faint.
Below `980px` the two sit side by side in a wrapping row.

### The Stamps (signature)

Two verdicts, side by side, ruled above and below with hairlines, in a grid of
`minmax(16rem, 1fr)` columns with a `2rem` gap. Each stamp is a two-row grid: the
key (Integrity / Authenticity) in Label, then the seal beside its reason. The seal
is the verdict word in Alegreya SC `1.1rem`, `.4rem .75rem .35rem` padding, a
`1.5px` border in `currentColor`, `3px` radius: Verdigris Lit for ok, Ochre Lit for
warn, Vermilion Pale for bad. The reason is Alegreya italic `.95rem` Muted. Below
`640px` the stamps stack.

### Chips

- **Style:** Label voice (Alegreya SC `.76rem`, `.04em`), `.1rem .5rem` padding,
  pill, `1px` border. Plain: transparent ground, Ash border, Veiled text — used for
  kinds, scopes, visibility.
- **Verdict variants:** ok (Sphere ground, Verdigris Dim border, Verdigris Lit
  text), warn (Ochre Ground, Ochre border, Ochre Lit text), bad (Dried Blood ground,
  Robe border, Vermilion Pale text). An optional `1em` stroked icon sits before the
  word.
- **Mono variant:** the same chip in Chivo Mono with tracking removed, for ids and
  tags.

### Buttons

- **Shape:** `4px` radius, `1px` border, `500 .92rem` Alegreya Sans, `.55rem .9rem`
  padding, `.45rem` gap for an inline icon.
- **Default:** Soot ground, Ash border, Lit text. Hover: Smoke ground, Cinder border,
  `160ms` ease.
- **Primary:** Robe ground and border, Robe Ink text. Hover keeps Robe and brightens
  the border to Vermilion Lit. One per view: "Copy pull command" on the overview,
  the selected module on the modules page, "Copy merge commands", "New project",
  "Sign in".
- **Small:** `.35rem .6rem` padding at `.82rem`; the copy button inside a command
  row, pager arrows, module switches.
- **Focus:** the global ring, `1.5px` Vermilion at `3px` offset.
- **State:** the copy button swaps its label to "Copied" / "Copiado" for 1400ms. No
  toast, no icon change.

### Command Rows

Soot ground, hairline border, `4px` radius, `.55rem .7rem` padding, Chivo Mono
`.78rem` Lit. Inline: the code grows and wraps (`pre-wrap`, `overflow-wrap:
anywhere`) with a small copy button at the end. Stacked (`.cmd.stack`): code above,
button below left-aligned — used for the primary pull command in the gloss and for
multi-line merge commands.

### Tables

Full width, collapsed borders, `.9rem` body, tabular numerals. Headers in Label
(Alegreya SC `.76rem` Muted, `500`) with a hairline below; cells padded `.55rem
1.1rem .55rem 0` with a Smoke rule below; the last column flush right. Title cells
are Alegreya `1rem` Lit with a Muted `.85rem` detail line (max `56ch`) beneath;
numeric cells right-aligned. Hover tints the row to Soot at 60%; a hovered title
turns Vermilion Lit. Wide tables scroll inside `.scroll`.

### The History Rail

A `1.4rem` dot column beside the rows. A `1px` Ash line runs the full height; each
row carries a `.7rem` dot ringed `1.5px` in Muted on a Pitch fill. The head dot is
filled and ringed in Vermilion; a governance commit's dot is ringed in Ochre Lit.
Rows are padded `.8rem` with a Smoke rule below and hold a wrapping line of digest,
date, authenticity chip and actors.

### Records, Citations and the Source View

- **Record** (`.rec`): a provenance entry at `.88rem` with a `1px` Ash left rule and
  `.6rem .8rem` padding; its type line is Label in Ochre Lit, or Verdigris Lit for a
  verification record.
- **Citation** (`.cite`): the one framed object in the apparatus — Soot ground,
  hairline, `4px`, `.8rem` padding, a `2.4rem` square icon cell in Label voice
  beside the locator.
- **Source view**: the cited source rendered in Read at `.98rem`, max `66ch`, behind
  a `1px` Ash left rule with `1.2rem` of inset; its headings in Alegreya `1.35rem`.
- **Raw block**: a `details` with a Label-voice summary opening Chivo Mono `.75rem`
  on Soot.

### Inputs / Fields

- **Search:** Soot ground, hairline, `4px`, `.3rem .6rem`, Muted icon, a `/` hint in
  a `3px` Faint keyboard cap; min `14rem` in the top bar, flexible in row tools.
- **Select:** Soot ground, hairline, `4px`, `.28rem .5rem`, Lit text at `.9rem`.
- **Form fields:** Soot ground, hairline, `4px`, `.5rem .6rem`, Alegreya Sans
  `.95rem` Lit; textareas switch to Chivo Mono `.8rem` for keys. Labels are the
  Label voice stacked above the field with `.3rem` gap; forms max `40rem`.
- **Focus:** the global vermilion ring. No error state is built.
- **Notice:** Ochre Ground with an Ochre border and Ochre Lit text, `4px`, `.6rem
  .8rem`, `.88rem` — the one informational surface, used for the "example data"
  disclosure on the proposal.

### Navigation

- **Top bar:** sticky, Pitch at 92% over a `6px` blur, hairline below. The wordmark
  is Alegreya 700 `1.25rem` `.02em` Lit with the *i* in Vermilion Lit. Crumbs are
  Alegreya Sans `.95rem`: links in Veiled, separators in Faint, the current brain
  in Lit 500, followed by the tag select. Language switch in Label voice; avatar a
  `26px` Sphere disc with a Lit small-cap initial.
- **Tabs:** Alegreya Sans `.95rem` Veiled, hover to Lit without underline, the
  current tab in Lit with a `2px` Vermilion underline overlapping the row's
  hairline. Counts in a Soot pill in Chivo Mono `.76rem` Muted.
- **Links:** Vermilion Lit, no underline at rest; hover to Lit with an underline at
  `.18em` offset. Links inside the crumbs and the gloss's marginal column take the
  parchment tier of their context instead.

### Cards

Exactly two. The **sign-in card**: Soot, hairline, `6px`, `1.3rem` padding, a stack
of full-width buttons with a Label-voice "or" between groups, max `24rem`. The
**project container** on the dashboard: hairline, `6px`, overflow hidden, a Soot
header strip with the project name at `1.15rem`, then brain rows on a `1.3fr 7rem
1fr auto` grid with Smoke rules between, each carrying the name in Alegreya
`1.05rem` Lit, a Muted description, verdict chips and a digest.

### Named Rules

**The One Primary Rule.** A view carries one `.btn.primary`. A second primary action
on the same surface means the first was not primary.

**The Copied Rule.** The only state change in the system is a copy button swapping
its label for 1400ms. Nothing else animates beyond a `160ms` ease on ground and
border, and `prefers-reduced-motion` removes even that.

## Do's and Don'ts

### Do:

- **Do** compose every brain surface as a folio: `11rem` margin, text, `19rem` gloss,
  `2.2rem` between, collapsing to one column under `980px`.
- **Do** put the sphere and canto in the running head and one verse in the
  epigraph, both in the left margin, both in Muted.
- **Do** keep every dark value in the warm ramp Pitch, Soot, Smoke, Ash, Cinder, and
  every text value in Lit, Veiled, Muted, Faint. Reach for the next tier, not an
  opacity.
- **Do** ration Vermilion to one primary button per view, links, the active tab
  underline, the focus ring, the head dot, the running-head sphere name and the
  wordmark's *i*.
- **Do** pronounce every verdict as a separate stamp with its reason beside it, in
  Verdigris Lit, Ochre Lit or Vermilion Pale, outlined not filled.
- **Do** set anything the protocol produced — digests, commands, counts — in Chivo
  Mono with tabular numerals, and keep digests' short prefix in Lit 500.
- **Do** set every label, running head, table header, chip and stamp in Alegreya SC
  at `.76rem` with `.04em` tracking; small caps are the case.
- **Do** keep reading text at `66ch` in Alegreya `1.05rem` / 1.55.
- **Do** draw structure with hairlines (`1px` Ash) and inner rules (`1px` Smoke), and
  mark records and sources with a single left rule.
- **Do** leave protocol words untranslated in both languages; translate only the
  surrounding sentence.
- **Do** list any new hex in the Colors section with the picture it was measured from
  before using it.

### Don't:

- **Don't** fuse integrity and authenticity into one badge, one colour or one check
  mark. Two stamps, always.
- **Don't** use verdigris or ochre for anything that is not a verdict — no
  decorative green, no ochre headings, no "success" buttons.
- **Don't** paint vermilion as a panel, a section ground, a large fill or a second
  primary button on the same view.
- **Don't** put a kicker, eyebrow or category line above a heading. The running head
  is the only overline, and it lives in the margin.
- **Don't** add a `box-shadow`, a glow or a gradient to raise an element. Step up the
  tonal ramp instead.
- **Don't** add a third card. Sign-in and the project container are the two; brain
  pages are folios, not card grids.
- **Don't** introduce a neutral grey, a cool black, a pure white or a hex that is not
  in this file. Robe Ink is the single legibility exception already recorded.
- **Don't** set a heading in Alegreya Sans, a button in Alegreya, or a digest in
  anything but Chivo Mono.
- **Don't** uppercase labels with CSS; the small-cap face is the case.
- **Don't** translate snapshot, trust root, scope, canonical, attributable,
  composition, Merkle root, head or block id.
- **Don't** animate anything beyond the `160ms` ease on ground and border and the
  Copied label swap; no toasts, no spinners, no entrance motion.
- **Don't** show a verdict as an icon alone. A check without its word and its reason
  is the forge default this system refuses.
