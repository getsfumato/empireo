---
name: empireo
description: A forge for brains — a top bar, a brain header with its tabs, content beside a metadata rail, two verdict stamps that never fuse — on the Oktubre cover's black, paper and red, in Archivo, with Doré's rose where a page has something to say.
colors:
  pitch: "#131313"
  soot: "#191a19"
  smoke: "#242625"
  ash: "#373a38"
  cinder: "#4b4f4c"
  lit: "#e7ebe4"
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
  display:
    fontFamily: "Archivo (variable, width axis)"
    fontStretch: "68%"
    fontWeight: 800
  text:
    fontFamily: "Archivo"
    fontSize: "0.9375rem"
    lineHeight: 1.5
  label:
    fontFamily: "Archivo"
    fontStretch: "88%"
    fontWeight: 600
    textTransform: "uppercase"
  mono:
    fontFamily: "Chivo Mono"
---

# empireo — how it looks

This is the second design system (ADR-0011). It replaces "the glossed page" of October 2026: the folio, the
running heads named after the Comedy, Alegreya, the linocuts and the rule that nothing moves are all retired.

**Where the truth is.** A screen is drawn before it is built. The drawings are static pages in
[`design/v2`](design/v2/README.md) — foundations, type and mark, components, screens, landing, motion — and they
are the reference for how something should look. The values are in
[`apps/web/app/styles/tokens.css`](apps/web/app/styles/tokens.css). This file says what the system is and why;
it does not repeat either.

## The idea

empireo is a forge: someone who knows GitHub should read a brain's page without learning anything. So the
structure is the familiar one — where am I, what is this, its tabs, the content, the facts beside it — and what
is particular to a brain gets the emphasis: **two verdicts, always apart, each saying why** (ADR-0007).

The Comedy is in the name, the mark and the art. It is not in the words of the interface: no surface is named
after a sphere, no verse is quoted.

## Layout

- **Top bar**: the lockup, the search (inside a brain it searches that brain; elsewhere it opens the command
  palette), the language, the account.
- **Brain header**, on every page of a brain: owner / project / **name** as the page's h1, visibility, the tag
  being read, Install. Under it, line tabs with a single red indicator that travels to the current one.
- **`main.forge`**: a content column and a 312 px rail of metadata. Variants: `norail`, `wide`, `narrow`, and
  `page` for pages outside a brain. Inside a brain a page's own title is an h2 (`.pagehead`).
- Content is capped at 1280 px; gutters scale with the window. Below 768 px the rail goes under the content and
  the tabs scroll sideways.

## Colour

The palette is measured from three images, not chosen (see `PRODUCT.md`, Brand Commitments). Components never
name a primitive: they use the semantic layer, which carries shadcn's names (`--background`, `--card`,
`--primary`, `--border`, `--ring` …) plus empireo's own.

- **Red is committed, not sprinkled**: the mark's apex, the wordmark, the active tab, the primary action, the
  focus ring, links. Nothing else is red unless it failed.
- **Verdigris and ochre mean a verdict and nothing else**: `--verdict-ok`, `--verdict-warn`, `--verdict-bad`,
  each with its `-bg` and `-border`. Integrity and authenticity are two stamps, never one badge and never one
  colour for both.
- One theme, dark.

## Type

Archivo, one family in three voices set by its width axis: a condensed heavy **display** (the brain's name, page
titles, the landing), a normal-width **text**, and caps **labels** (table heads, the names of the verdicts).
Chivo Mono for digests, fingerprints, commands and counts. Both are served by `next/font`.

## The mark

Ten points in a triangle, nine paper and one vermilion at the apex. Under 24 px it is drawn with six. As a
loader (`<Orbit>`) the red point goes to the centre and each row becomes a ring around it; the innermost turns
fastest. The wordmark is live text in the display voice.

## Components

`apps/web/components/ui` holds the primitives in shadcn's shape (variants with cva, `cn`, Radix behind every
overlay): button, dialog, menu, tooltip, toast. empireo's own parts sit beside them in `components/`: the two
stamps, the digest that copies itself, the command to paste, the history rail, the brain header and tabs, the
install status, the command palette, the rose.

**The look is in named classes**, carried from the design into `apps/web/app/styles/` inside Tailwind's
`components` layer: `.btn` and its modifiers, `.chip`, `.stamp`, `.tbl`, `.box`, `.field`, `.menu`, `.dialog`,
`.toast`, `.notice`, `.sk` … A component chooses among them. A Tailwind utility may adjust one instance and
wins by layer order; a new look is a new named class, drawn first.

## Art

Public domain, as SVG in two inks. **Doré's rose** (1868) is a part with states, and each state says something:
whole on the landing and the sign-in; a dashed layout where a brain has nothing published; without its centre
where an address leads nowhere; printed out of register where a read failed. Three **line engravings after
Caravaggio** carry the landing's three verbs. Art never decorates a working screen.

On the landing the rose is drawn by a fragment shader where WebGL is available: the same picture, lit by a lamp
that follows the pointer, with a slow wave of light and a few sparks. One texture, one draw call, stopped off
screen, one still frame under reduced motion. Without WebGL the masked layers are the picture.

## Motion

The interface answers, briefly, and says each thing once. Six durations (`--dur-press` 80 ms to `--dur-mark`
520 ms) and three curves are tokens. Only transform, opacity and clip-path move. A list arrives staggered
(`.rise`), a verdict is stamped, the tab indicator travels, a layer rises, a control gives a little under a
press, a copy turns into a check. Loading shows the shape of what is coming (`.sk`) or the orbit. All of it is
off under `prefers-reduced-motion`.

## Words

Plain and direct; Spanish is rioplatense. Protocol terms stay in English in both languages (ADR-0008). An error
says what happened and what was not changed. Outside the product it is "brain as a service"; a brain is
knowledge that can be shared and is never called a model. No invented numbers, quotes or customers.

## Not done yet

- The engravings after Caravaggio come from screen captures; before a public launch they are redone from scans
  with a recorded source.
- The wordmark is live text; an outlined SVG lockup waits for the font file.
- A social image with the lockup, a light theme, and touch targets under 44 px on a few dense rows.
