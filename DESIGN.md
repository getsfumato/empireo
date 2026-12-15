---
name: empireo
description: A brain shown as a glossed page — evidence at the centre, provenance and signatures in a smaller hand around it, two verdict stamps that never fuse — on the Oktubre cover's black, paper and red.
colors:
  pitch: "#131313"
  soot: "#191a19"
  smoke: "#242625"
  ash: "#373a38"
  cinder: "#4b4f4c"
  lit: "#e7ebe4"
  paper: "#e7ebe4"
  veiled: "#acb2ac"
  muted: "#8c928d"
  faint: "#7f8681"
  vermilion: "#e52216"
  vermilion-lit: "#f4543e"
  vermilion-pale: "#ffb0a3"
  robe: "#bc2925"
  dried: "#6f1915"
  verdigris: "#7d9177"
  verdigris-lit: "#a2b69b"
  verdigris-dim: "#5a6d55"
  sphere: "#18201a"
  ochre: "#ae8554"
  ochre-lit: "#c99e6c"
  ochre-ground: "#2a2117"
typography:
  wordmark:
    fontFamily: "Michelangelus Bold as SVG outlines (design/brand/logo); never loaded as a font"
    fontSize: "1.5rem lockup height in the top bar; min(100%, 17rem) stacked on the landing"
    fontWeight: 700
    letterSpacing: "0"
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
  reason:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "0.95rem"
    fontWeight: 400
    lineHeight: 1.35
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
  tagline:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "1.25rem"
    fontWeight: 400
    lineHeight: 1.4
  source-heading:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "1.35rem"
    fontWeight: 500
    lineHeight: 1.15
  project-name:
    fontFamily: "Alegreya, Iowan Old Style, Palatino Linotype, Georgia, serif"
    fontSize: "1.15rem"
    fontWeight: 500
    lineHeight: 1.15
  record:
    fontFamily: "Alegreya Sans, Gill Sans, Segoe UI, system-ui, sans-serif"
    fontSize: "0.88rem"
    fontWeight: 400
    lineHeight: 1.5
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
  tab: "2px"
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
  landing: "2.4rem"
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
    textColor: "{colors.paper}"
    rounded: "{rounded.control}"
    padding: "0.55rem 0.9rem"
  button-primary-hover:
    backgroundColor: "{colors.dried}"
    textColor: "{colors.paper}"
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
    backgroundColor: "{colors.dried}"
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
    rounded: "{rounded.tab}"
    padding: "0.55rem 0.75rem"
  tab-hover:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.tab}"
  tab-active:
    backgroundColor: "{colors.robe}"
    textColor: "{colors.paper}"
    rounded: "{rounded.tab}"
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
    width: "26rem"
  avatar:
    backgroundColor: "{colors.sphere}"
    textColor: "{colors.lit}"
    rounded: "{rounded.round}"
    size: "26px"
  top-bar:
    backgroundColor: "color-mix(in srgb, #131313 92%, transparent)"
    textColor: "{colors.veiled}"
    height: "50px"
  motif:
    backgroundColor: "transparent"
    textColor: "{colors.paper}"
    width: "7.5rem"
---

# Design System: empireo

## Overview

**Creative North Star: "The Glossed Page"** (la página glosada)

A brain is shown the way a mediaeval text is shown: the evidence sits in the centre
column, and everything derived from it, and everyone who wrote or signed it, is
written around it in a smaller hand. The page is a folio with three columns — a
left margin that carries one linocut motif and a running head, the text, and a gloss
column on the right where the trust root, the last commits, the tags and, last and
quiet, the pull command live. On a block page the apparatus is literal: the
statement in the text, its provenance records and citations in the gloss. The forge
default this refuses is a file list with one green "verified" check.

The material world is the *Oktubre* cover. The ground is the cover's black and its
greys, neutral-cool with no umber; the text is its paper white descending through
three tiers; its red is committed at page scale — the wordmark, a 2px rule under
the top bar, the landing title, the active tab and the primary action as solid
blocks of the cover's darker red carrying paper type. Two further hues exist only to
pronounce verdicts: verdigris for what is intact or authorized, ochre for what is
unsigned, attributable or pending. They are never mixed into one badge. Every colour
was measured by k-means in CIELab from the cover (and, for the verdicts, from
Michelino) and then shifted only in L for UI tints; nothing was chosen by taste.

The voice is literary without quotation: each surface carries a running head that is
only a name — a celestial body or a place — and no verse is quoted anywhere. Every protocol word
(snapshot, trust root, scope, canonical, attributable, composition, Merkle root, claimed)
stays untranslated and exact in both UI languages, with one exception: the verdict
words on a seal or a verdict chip (intact, failed, authorized, unsigned, attributable,
unauthorized) read in the reader's language, and the exact protocol state stays one
hover away in the seal's title. Illustration is a set of original
linocuts, authored as SVG in two inks on black with a cut edge, one small motif per
surface in the folio margin; there is no hero plate and the cover itself is never
reproduced. The CLI is the writer but stays in the background: commands appear only
where a task needs one. Depth is flat: hairlines and tonal layering, no shadows.
Motion is one state change (Copied) and 160ms eases.

**Key Characteristics:**

- Three-column folio: margin, text, gloss; evidence centred, apparatus around it.
- Oktubre ground: the cover's black with cool greys, and three tiers of its paper white; no warm umber, no parchment.
- Red at page scale: wordmark, top-bar rule, landing title, the running-head name, and solid Robe blocks for the active tab and the primary action, always with paper type.
- Two verdict hues, verdigris and ochre, used for verdicts only and never fused.
- Four faces with one job each: Alegreya reads, Alegreya SC labels, Alegreya Sans operates, Chivo Mono digests.
- A linocut motif and a running head in the left margin; no epigraph, no kicker or eyebrow above any heading.
- Flat depth: hairlines, left rules and tonal steps; no box-shadow anywhere.
- Every hex on screen is measured and listed here with its origin.

## Colors

One picture leads and one supplies the verdicts, measured not chosen: the *Oktubre*
cover (Rocambole) for the black, the greys, the paper white and the reds; Domenico
di Michelino's *Dante and the Comedy* for the verdigris spheres and the ochre trim.
UI tints move only L in Lab with a and b fixed.

### Primary

- **Vermilion** (`#e52216`): the cover's red, 12.5% of its pixels. The wordmark, the
  `2px` rule under the top bar, the landing title (large bold type at 4.0:1 on
  Pitch), the head dot on the history rail, the focus ring, the text-selection
  ground, and the one red accent inside each linocut motif.
- **Vermilion Lit** (`#f4543e`): Vermilion raised in L for small text on the ground —
  links, the name in the running head, a hovered title in a table.
- **Vermilion Pale** (`#ffb0a3`): ink for text that sits on Dried — the bad chip and
  the bad stamp seal.
- **Robe** (`#bc2925`): the cover's darker red. The ground of the active tab block
  and of the primary button, both carrying paper type at 5.6:1; also the bad chip's
  border and the primary button's hover border.
- **Dried** (`#6f1915`): the cover's deepest red. The bad-verdict ground and the
  primary button's hover ground.

### Secondary (verdict: intact, authorized, validated)

- **Verdigris** (`#7d9177`): the spheres of Michelino's heaven. The base hue; in the
  mocks it is reached through its tints rather than used flat.
- **Verdigris Lit** (`#a2b69b`): the ok chip's and ok stamp's text, and the type
  line of a verification record.
- **Verdigris Dim** (`#5a6d55`): the ok chip's border.
- **Sphere** (`#18201a`): the cover's green-black, the ok chip's ground and the
  avatar's ground.

### Tertiary (verdict: unsigned, attributable, pending_review)

- **Ochre** (`#ae8554`): the robe's trim and Florence's walls. The warn chip's and
  the notice's border.
- **Ochre Lit** (`#c99e6c`): the warn chip's and warn stamp's text, the notice's
  text, the governance dot's border on the history rail, the type line on a
  provenance record.
- **Ochre Ground** (`#2a2117`): the warn chip's and the notice's ground.

### Neutral

Grounds — the cover's black and its greys, neutral-cool:

- **Pitch** (`#131313`): the cover's black, 60% of its pixels. The page, the ring of
  the rail's idle dots, the black slivers cut into the folio motif, and the text
  colour of a selection.
- **Soot** (`#191a19`): panels and inputs — search, select, form fields, command
  rows, buttons at rest, a hovered tab, the tab count pill, the citation box, raw
  JSON, the sign-in card, a project's header strip, a selected catalog class.
- **Smoke** (`#242625`): a hovered button, and the lighter row rule inside tables,
  the rail, lists and the phone-stacked module table.
- **Ash** (`#373a38`): the hairline — the rule under the tab row, around controls,
  above each gloss section, the stamps' rules, the left rule on a record or source
  view, the border of a plain chip.
- **Cinder** (`#4b4f4c`): the strong line — a hovered button's border.

Paper — the cover's white and its light grey; Muted and Faint lifted in L so they
hold 4.5:1 on Soot:

- **Lit** (`#e7ebe4`): the cover's white. Headings, titles in tables, digests' short
  prefix, input text, button labels, the current crumb, a hovered link or tab.
- **Paper** (`#e7ebe4`): an alias of Lit under its own custom property, used where
  type sits on a red block (the active tab, the primary button) and for the cut
  strokes of every linocut motif. Same value; kept as a separate name so the motifs
  and the red blocks follow one token.
- **Veiled** (`#acb2ac`): the cover's light grey. Body text, reading text, digests,
  tabs at rest, the plain chip, details summaries.
- **Muted** (`#8c928d`): labels, running heads, table headers, metadata, gloss
  terms, the stamp's reason, the "or" between sign-in options.
- **Faint** (`#7f8681`): the quietest voice — breadcrumb separators, marginal links,
  keyboard hints, an empty cell's dot.

### Named Rules

**The Oktubre Leads Rule.** The page is the cover's black, its paper and its red,
at page scale: the wordmark, the rule under the top bar, the landing title, the
running-head name, the active tab block and the primary button are red. Red is
still never a section ground or a panel; it is a line, a word, or one block the hand
is about to act on.

**The Red Blocks Carry Paper Type Rule.** Wherever red is a block (the active tab,
the primary button) the ground is Robe and the type is Paper, 5.6:1. Black type on
Vermilion fell under 4.5:1 at tab size and is not used; Vermilion itself is a
ground only for the text selection.

**The Two Verdicts Rule.** Integrity and authenticity are two stamps, two reasons,
two colours. They never fuse into one badge or one colour, and verdigris and ochre
are verdict colours only: they never decorate, never mark a category, never
indicate a state that is not a verdict.

**The Measured Only Rule.** No hex appears in the UI that is not listed in this file
with its origin. Every ground and paper tier is the cover or the cover moved only
in L; the verdicts are Michelino moved only in L. There is no legibility exception
left in the system.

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

- **Wordmark**: never live text. The horizontal S lockup from `design/brand/logo`
  (the Empyrean rings beside "empireo" in Michelangelus Bold, as outlines) is
  inlined as SVG `1.5rem` tall in the top bar; the landing carries the stacked
  lockup at `min(100%, 17rem)`. Paper rings, Vermilion point, Vermilion word on
  the cover's black. See Logo below.
- **Headline** (Alegreya 500, `clamp(1.6rem, 2.6vw, 2.1rem)`, 1.15, `text-wrap:
  balance`): the page's `h1` — the brain name, the module name, a block title.
- **Title** (Alegreya 500, `1.45rem`, 1.15): plain `h2`; the project name on the
  dashboard sits at `1.15rem`.
- **Title, small caps** (Alegreya SC 500, `1.05rem`, 1.3, `.04em`): `h2.sc`, the
  heading of every gloss section and every apparatus block; `h3` is the same voice
  at `1rem`.
- **Read** (Alegreya 400, `1.05rem`, 1.55, max `66ch`): descriptions, statements,
  the source view (`.98rem`). The landing tagline is Read raised to `1.25rem` in Lit.
- **Reason** (Alegreya italic 400, `.95rem`, 1.35, Muted): the stamp's reason beside
  its seal. The only italic in the system; nothing else is set in it.
- **Body** (Alegreya Sans 400, `16px`, 1.5, Veiled): everything the page operates
  with — tabs and crumbs (`.95rem`), buttons (500, `.92rem`; primary 700), inputs
  (`.95rem`), gloss column (`.92rem`), metadata (`.92rem`), table cells (`.9rem`),
  details (`.85rem`).
- **Label** (Alegreya SC 400, `.76rem`, `.04em`, Muted or Faint): running heads,
  table headers, chips, form labels, gloss terms, the entry number, the stamp's key,
  the citation icon, the "or" between sign-in options, the language switch
  (`.8rem`), details summaries (`.78rem`), the metadata label of a phone-stacked
  table cell. Small caps are the case; nothing is uppercased by CSS.
- **Seal** (Alegreya SC, `1.1rem`, line-height 1, `.04em`): the verdict word inside
  a stamp.
- **Digest** (Chivo Mono 400, `.82rem`, `.01em`, Veiled; the short prefix Lit 500):
  every hash, fingerprint and block id. Inline `code`/`kbd` sit at `.88em`.
- **Command** (Chivo Mono, `.78rem`, 1.5, Lit): a command in a command row; raw JSON
  at `.75rem`; tab counts and catalog counts at `.76rem`/`.8rem`.

### Named Rules

**The One Job Rule.** Alegreya reads, Alegreya SC labels, Alegreya Sans operates,
Chivo Mono digests. A heading is never set in the sans; a button is never set in
the serif; a digest is never set in anything but the mono.

**The Running Head, Not Eyebrow Rule.** A name, and only a name, lives in the left
margin as a book's running head (small caps, the name in Vermilion Lit). No cantica,
no roman numeral. No kicker, eyebrow or category label is placed above a heading in
the text column. No two surfaces share a name. The proposals list and the proposal
itself are one surface and share one. A plate may be shared; a name may not.

**The No Quotation Rule.** The Comedy gives the running heads their names and nothing
more. No verse is quoted anywhere in the interface — no epigraph in the margin, no
motto on the landing, no line under a heading.

**The Protocol Words Rule.** Protocol terms stay in their exact English form in both
languages: snapshot, trust root, scope, canonical, attributable, composition, Merkle
root, claimed, head, block id. The tabs keep their technical names; the running head is a
name and nothing else.

## Layout

**The folio.** `main.folio` is a three-column grid — `11rem` margin, `minmax(0,
1fr)` text, `19rem` gloss — with a `2.2rem` column gap, `max-width: 1400px`,
centred, padded `1.6rem` top, the gutter at the sides and `4rem` at the foot. The
text column is itself a grid with `1.6rem` row gap; the gloss column a grid with
`1.5rem` row gap at `.92rem`. `.folio.two` and `.folio.wide` drop the gloss and keep
the margin.

**The margin** holds, top to bottom, the linocut motif (`7.5rem` wide, `-.2rem` up
and `.9rem` below), the running head (small caps, `.76rem`, padded `.35rem` above),
and on the block page the marginal link back to the module at `1.6rem` below in
Faint. Nothing else lives there.

**The gloss** is a stack of sections, each ruled above with a hairline and padded
`.8rem`; inside, `dl` lists set terms in Label beside values on a two-column
`auto 1fr` grid with `.25rem .8rem` gaps. When a surface has a command, it is the
last section of the gloss, not the first.

**The landing** is one centred column, `max-width: 34rem`, padded `clamp(3rem, 12vh,
7rem)` above and `5rem` below, with a `2.4rem` gap between the centred name block
(title, tagline, lede) and the sign-in card at `26rem`. No facts, no plate, no
second column.

**Chrome.** A sticky top bar (`min-height: 50px`, Pitch at 92% over a `6px` blur,
`2px` Vermilion rule below) holds the wordmark, the crumbs with their tag select, a
spacer, the search, the language switch and the avatar, spaced `1.1rem`. The tab
row sits directly under it: tabs padded `.55rem .75rem` with `.35rem` above and
below, `.25rem` gap, horizontally scrollable with the scrollbar hidden, hairline
below.

**Spacing rhythm.** Observed steps: `.35rem` (inside a line), `.6rem` (between
controls, after a gloss paragraph), `.8rem` (section padding, rail rows), `1.1rem`
(top-bar items, table cell gaps), `1.6rem` (between text blocks), `2.2rem` (between
columns), `2.4rem` (landing blocks). Gutter is `max(16px, safe-area-inset-left)`.

**Collapse ladder.**

| Below | What changes |
| --- | --- |
| `980px` | the folio becomes one column; the margin turns into a wrapping row with the motif at `3.5rem` beside the running head, the marginal link hidden; the sign-in card stretches; brain rows collapse to name and actions with the digest on its own line |
| `640px` | the search leaves the top bar; the tag select and the ancestor crumbs (handle, project) leave the crumbs, leaving the brain name; the tab row scrolls without a right-edge fade, a focused tab keeps `scroll-margin`, and tabs widen to `.55rem 1rem`; the language switch shows its two-letter abbreviation; the stamps stack; the module table reflows (`.tbl.stack`: header hidden, name and description full width, one metadata line with its small-cap label, the index column hidden); the wide title cell narrows to `14rem` |

### Named Rules

**The Folio Rule.** Every brain surface is a folio: margin, text, gloss. New
surfaces take the grid as given and decide only whether the gloss column is present
(`.folio.two`) — they do not invent a fourth column or a card grid.

**The Gloss Is Smaller Rule.** Everything in the gloss column is set one step
quieter than the text column (`.92rem`, headings in small caps, terms in Label).
The apparatus never competes with the text.

**The No Hero Plate Rule.** The landing is the name, one line and the sign-in.
Illustration is limited to one small linocut motif per surface in the folio margin,
`7.5rem` on desktop and `3.5rem` on phones; the landing carries none.

## Elevation & Depth

Flat. There is no `box-shadow` anywhere in the system. Depth is conveyed by tonal
steps on one cool ramp — Pitch for the page, Soot for anything that is a surface or
a control, Smoke for a hovered control or a quiet row rule, Ash for the hairline,
Cinder for a strong line — and by a single left rule on a record, a citation or a
source view. The top bar floats by being Pitch at 92% over a `6px` backdrop blur
and by its `2px` red rule, not by a shadow. A hovered table row tints to Soot at
60%. The one red block on a view (active tab or primary button) is the strongest
figure on the page and needs no edge at all.

### Named Rules

**The Hairline Rule.** Structure is drawn with `1px solid` Ash (`--rule`) and
`1px solid` Smoke for inner rows. Four hairlines make a card, and the system has
exactly two cards (sign-in, project) and one framed citation.

**The Flat Binding Rule.** If an element needs to feel raised, give it the next
tonal step up (Soot, then Smoke), never a shadow.

## Shapes

Tight corners on everything that is a control and softer corners on the two
cards: `2px` on the focus ring and on tabs; `3px` on the stamp seal, keyboard hint
and swatches; `4px` on buttons, inputs, search, select, command rows, the citation
box, raw JSON and a selected catalog class; `6px` on the sign-in card and the
project container; `999px` pills for chips and tab counts; `50%` for the avatar and
the rail dots. The focus ring is `1.5px solid` Vermilion at `3px` offset with a
`2px` radius.

Stamps are outlines, not fills: a `1.5px` border in `currentColor` around the
verdict word, so the colour reads as ink on paper rather than a painted badge.
Chips are the opposite — a tinted ground with a border one step stronger than the
ground — and, with the active tab and the primary button, are the only tinted fills
in the system. Records, citations and the source view are marked off by a single
`1px` left rule in Ash.

The linocut motifs are the system's one organic form: seeded SVG plates in a 160
viewbox, every shape a jittered polygon or a tapered gouge sliver filled in Paper,
one accent (a centre, a bit, an initial, a flag) filled in Vermilion, the whole
plate passed through a fractal-noise displacement filter (`baseFrequency 0.035 0.05`,
scale `1.8`) so edges read as cut, not drawn. Six motifs: rings (overview, and
search), folio (modules, block, and the unreadable brain, STIGIA), sun (catalog),
barque (history), key (trust, settings, onboarding), flags (proposals, projects).

### Named Rules

**The One Edge Rule.** A record, a citation or a quoted source is marked by one left
rule, never by a box.

**The Outline Verdict Rule.** The verdict stamp is an outline in the verdict colour
with its reason beside it in italic; it is never a filled badge, and never a check
icon alone.

**The Two Inks Rule.** A motif is Paper and Vermilion on the page's black, cut by
the gouge filter, nothing else: no grey, no gradient, no third ink, no reproduction
of the cover.

## Components

### The Motif and the Running Head (signature)

The left margin of every folio. First the surface's linocut (`.motif-wrap svg`,
`7.5rem` wide, `3.5rem` on phones), then the running head: the surface's name in
Vermilion Lit 500 (**EMPIREO**). There is no cantica and no numeral, and no epigraph
below it. Below `980px` the motif and the running head sit side by side in a wrapping
row.

A running head is one name, a celestial body or a place. Search does not use the
folio plate.

| Surface | Name | Plate |
| --- | --- | --- |
| Projects | LUNA | flags |
| Project | FIRENZE | flags |
| New project | VENERE | flags |
| Overview | EMPIREO | rings |
| Module | STELLE FISSE | folio |
| Block | SATURNO | folio |
| Catalog | SOLE | sun |
| Search | MARTE | rings |
| History | PRIMO MOBILE | barque |
| Trust | GIOVE | key |
| Proposals | MERCURIO | flags |
| Brain settings | EDEN | key |
| Onboarding | LA PORTA | key |
| Account settings | RAVENNA | key |
| Missing page | SELVA | — |
| Page that could not be read | DITE | — |
| Brain that could not be read | STIGIA | folio |

### The Logo (signature)

The mark is the Empyrean: four rings around a red point, each ring cut open
once, the openings turned by the golden angle from ring to ring so none line
up. The point has the diameter of the tittle of the i in the wordmark, which is
"empireo" in Michelangelus Bold shipped as SVG outlines (the licence allows use,
not distribution: the TTFs never enter the repository and the product never
loads the font). The mark is drawn four times for four size bands (one ring up
to `20px`, two to `40px`, three to `72px`, four above) and the rendered height
picks the construction. On the cover's black the rings are Paper and the point
and the word are Vermilion; on paper the rings and the word are Pitch and the
point and the tittle are Vermilion. One ink: the point takes the ink. Clear
space is one x-height of the word. Where it lives: the S lockup at `1.5rem` in
the top bar, the stacked lockup on the landing, `favicon.svg` on the black tile,
`og-image.svg` for cards. Files and construction: `design/brand/`.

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
  text), warn (Ochre Ground, Ochre border, Ochre Lit text), bad (Dried ground, Robe
  border, Vermilion Pale text). An optional `1em` stroked icon sits before the word.
- **Mono variant:** the same chip in Chivo Mono with tracking removed, for ids and
  tags.

### Buttons

- **Shape:** `4px` radius, `1px` border, `500 .92rem` Alegreya Sans, `.55rem .9rem`
  padding, `.45rem` gap for an inline icon.
- **Default:** Soot ground, Ash border, Lit text. Hover: Smoke ground, Cinder border,
  `160ms` ease.
- **Primary:** Robe ground and border, Paper text at weight 700. Hover darkens the
  ground to Dried and keeps the Robe border. Present only where the web itself acts:
  "Use a passkey" on the sign-in card, "New project" on the dashboard, "Add key" in
  settings. Brain surfaces carry none.
- **Small:** `.35rem .6rem` padding at `.82rem`; the copy button inside a command
  row, pager arrows, remove and revoke actions.
- **Focus:** the global ring, `1.5px` Vermilion at `3px` offset.
- **State:** the copy button swaps its label to "Copied" / "Copiado" for 1400ms. No
  toast, no icon change.

### Command Rows

Soot ground, hairline border, `4px` radius, `.55rem .7rem` padding, Chivo Mono
`.78rem` Lit. Inline: the code grows and wraps (`pre-wrap`, `overflow-wrap:
anywhere`) with a small copy button at the end. Stacked (`.cmd.stack`, `pre.cmd`):
code above, button below left-aligned — used for multi-line merge commands. A
command row appears in two places only: the last gloss section of the overview
(the pull command) and inside a collapsed `details` on the proposal (the merge
commands). The settings login command is inline `code` in a Muted sentence.

### Tables

Full width, collapsed borders, `.9rem` body, tabular numerals. Headers in Label
(Alegreya SC `.76rem` Muted, `500`) with a hairline below; cells padded `.55rem
1.1rem .55rem 0` with a Smoke rule below; the last column flush right. Title cells
are Alegreya `1rem` Lit with a Muted `.85rem` detail line (max `56ch`) beneath;
numeric cells right-aligned. Hover tints the row to Soot at 60%; a hovered title
turns Vermilion Lit. Wide tables scroll inside `.scroll`; the module table carries
`.tbl.stack` and reflows on phones instead, each row becoming a two-column block
with the name and description across the top and the count labelled in small caps
via `data-label`.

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
- **Focus:** the global vermilion ring. An invalid field keeps the hairline in Robe, and the message under it is Vermilion Pale at `.88rem` with `role="alert"`.
- **Notice:** Ochre Ground with an Ochre border and Ochre Lit text, `4px`, `.6rem
  .8rem`, `.88rem` — the one informational surface, used for the "example data"
  disclosure on the proposal.

### Navigation

- **Top bar:** sticky, Pitch at 92% over a `6px` blur, a `2px` Vermilion rule
  below. The wordmark is the S lockup from `design/brand/logo` inlined at
  `1.5rem`: paper rings, red point, red word.
  Crumbs are Alegreya Sans `.95rem`: links in Veiled, separators in Faint, the
  current brain in Lit 500, followed by the tag select; on phones only the brain
  name remains. Language switch in Label voice; avatar a `26px` Sphere disc with a
  Lit small-cap initial.
- **Tabs:** Alegreya Sans `.95rem` Veiled, `.55rem .75rem` padding, `2px` radius.
  Hover lifts the ground to Soot and the text to Lit, no underline. The current tab
  is a solid Robe block with Paper text at 500; its count inverts to Paper on a
  Paper outline. Counts at rest sit in a Soot pill in Chivo Mono `.76rem` Muted.
  On phones the row scrolls without a right-edge fade, a focused tab keeps `scroll-margin`, and the scrollbar stays hidden.
- **Links:** Vermilion Lit, no underline at rest; hover to Lit with an underline at
  `.18em` offset. Links inside the crumbs and the gloss's marginal column take the
  paper tier of their context instead.

### Cards

Exactly two. The **sign-in card**: Soot, hairline, `6px`, `1.3rem` padding, max
`26rem`, centred under the name; a stack of full-width buttons — GitHub, Google,
then a Label-voice "or" set as a word between two hairlines (`1fr auto 1fr`), then
the passkey primary — and a Muted `.8rem` line about identity. The **project
container** on the dashboard: hairline, `6px`, overflow hidden, a Soot header strip
with the project name at `1.15rem`, then brain rows on a `1.3fr 7rem 1fr auto` grid
with Smoke rules between, each carrying the name in Alegreya `1.05rem` Lit, a Muted
description, verdict chips and a digest.

### Named Rules

**The CLI In The Background Rule.** The CLI writes and the web reads, but the
interface does not advertise it. A command appears only where a task needs one — as
the last, quiet row of the gloss or inside a collapsed details block — never as the
primary action and never under a "From the CLI" heading. Primary buttons exist only
where the web itself acts: sign-in, new project, add key. A view may carry at most
one.

**The Copied Rule.** The only state change in the system is a copy button swapping
its label for 1400ms. Nothing else animates beyond a `160ms` ease on ground and
border, and `prefers-reduced-motion` removes even that.

## Do's and Don'ts

### Do:

- **Do** compose every brain surface as a folio: `11rem` margin, text, `19rem` gloss,
  `2.2rem` between, collapsing to one column under `980px`.
- **Do** put one linocut motif and a running head that is only a name in the left
  margin, the motif at `7.5rem` (`3.5rem` on phones), the name in Vermilion Lit.
- **Do** keep every dark value in the cool ramp Pitch, Soot, Smoke, Ash, Cinder, and
  every text value in Lit, Veiled, Muted, Faint. Reach for the next tier, not an
  opacity.
- **Do** commit red at page scale: the wordmark, the `2px` rule under the top bar,
  the landing title, the running-head name, the head dot, the focus ring, links in
  Vermilion Lit, and one Robe block per view with Paper type.
- **Do** pronounce every verdict as a separate stamp with its reason beside it, in
  Verdigris Lit, Ochre Lit or Vermilion Pale, outlined not filled.
- **Do** set anything the protocol produced — digests, commands, counts — in Chivo
  Mono with tabular numerals, and keep digests' short prefix in Lit 500.
- **Do** set every label, running head, table header, chip and stamp in Alegreya SC
  at `.76rem` with `.04em` tracking; small caps are the case.
- **Do** keep reading text at `66ch` in Alegreya `1.05rem` / 1.55.
- **Do** draw structure with hairlines (`1px` Ash) and inner rules (`1px` Smoke), and
  mark records and sources with a single left rule.
- **Do** put a command, when a task needs one, in the last gloss section or in a
  collapsed details block, with a small copy button.
- **Do** draw any new motif with the linocut generator: Paper strokes, one Vermilion
  accent, the gouge filter, a fixed seed.
- **Do** leave protocol words untranslated in both languages; translate only the
  surrounding sentence.
- **Do** list any new hex in the Colors section with the picture it was measured from
  before using it.

### Don't:

- **Don't** fuse integrity and authenticity into one badge, one colour or one check
  mark. Two stamps, always.
- **Don't** use verdigris or ochre for anything that is not a verdict — no
  decorative green, no ochre headings, no "success" buttons.
- **Don't** paint red as a section ground, a panel or a second block on the same
  view; and never set black type on Vermilion.
- **Don't** quote a verse of the Comedy anywhere — no epigraph, no motto, no
  attribution line. The running head is a name and nothing more: no cantica, no numeral.
- **Don't** put a kicker, eyebrow or category line above a heading. The running head
  is the only overline, and it lives in the margin.
- **Don't** make a command the primary action, add a "From the CLI" section, or put
  a command row at the top of a gloss.
- **Don't** add a hero plate, a background illustration, a second motif on one
  surface, or any reproduction of the cover.
- **Don't** add a `box-shadow`, a glow or a gradient to raise an element. Step up the
  tonal ramp instead.
- **Don't** add a third card. Sign-in and the project container are the two; brain
  pages are folios, not card grids.
- **Don't** introduce a warm umber, a parchment tint, a pure white or a hex that is
  not in this file.
- **Don't** set a heading in Alegreya Sans, a button in Alegreya, or a digest in
  anything but Chivo Mono.
- **Don't** uppercase labels with CSS; the small-cap face is the case.
- **Don't** translate snapshot, trust root, scope, canonical, attributable,
  composition, Merkle root, head or block id in running text. Verdict words on a seal
  or a verdict chip are the exception: translated, with the protocol state in the
  title.
- **Don't** animate anything beyond the `160ms` ease on ground and border and the
  Copied label swap; no toasts, no spinners, no entrance motion.
- **Don't** show a verdict as an icon alone. A check without its word and its reason
  is the forge default this system refuses.
