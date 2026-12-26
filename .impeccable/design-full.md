---
name: Empireo
description: A forge for brains — a top bar, a brain header with its tabs, content beside a metadata rail, two verdict stamps that never fuse — on the Oktubre cover's black, paper and red, in Geist, in sentence case, with Doré's rose printed in red where a page has something to say.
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
  black: "#000000"
typography:
  display:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(2.75rem, 4.72vw, 4.25rem)"
    fontWeight: 600
    lineHeight: 1.02
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.625rem"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.022em"
  heading:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.012em"
  text:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    letterSpacing: "0em"
  mono:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "0.86em"
    fontFeature: "tnum"
  micro:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.75rem"
  small:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.875rem"
  reading:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1rem"
  lede:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.0625rem"
  lead:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.25rem"
  name:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.375rem"
  figure:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.875rem"
  page:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "2rem"
  poster:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "2.25rem"
  closing:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(2rem, 3.34vw, 3rem)"
  sect:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(1.625rem, 2.36vw, 2rem)"
  hero-lede:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(1.0625rem, 1.32vw, 1.25rem)"
rounded:
  xs: "2px"
  sm: "4px"
  md: "6px"
  lg: "8px"
  2xl: "12px"
  pill: "999px"
components:
  button:
    backgroundColor: "{colors.smoke}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 13px"
  button-primary:
    backgroundColor: "{colors.robe}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 13px"
  chip:
    textColor: "{colors.veiled}"
    rounded: "999px"
    height: "22px"
    padding: "0 9px"
  chip-ok:
    backgroundColor: "{colors.sphere}"
    textColor: "{colors.verdigris-lit}"
    rounded: "999px"
  chip-warn:
    backgroundColor: "{colors.ochre-ground}"
    textColor: "{colors.ochre-lit}"
    rounded: "999px"
  seal-ok:
    backgroundColor: "{colors.sphere}"
    textColor: "{colors.verdigris-lit}"
    rounded: "999px"
    padding: "4px 10px"
  input:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    height: "38px"
    padding: "0 11px"
  tabs:
    textColor: "{colors.veiled}"
    height: "44px"
    padding: "0 12px"
  lockup:
    textColor: "{colors.lit}"
    size: "26px"
  box:
    backgroundColor: "{colors.soot}"
    rounded: "{rounded.lg}"
  command-row:
    backgroundColor: "{colors.pitch}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    padding: "8px 8px 8px 12px"
---

# Empireo — how it looks

The structure is the forge of ADR-0011: a top bar, a brain header with its tabs, content beside a rail. The look
on it was replaced on 2026-12-18. Only the name and the ten-dot mark were kept as fixed; the condensed capitals,
the caps labels, Archivo and Chivo Mono, the red wordmark and the red links are retired. What is here now is
simple, at the craft level of opencode and GitHub: black with the red rose.

**Where the truth is.** A screen is drawn before it is built. The drawings are static pages in
[`design/v2`](design/v2/README.md) — foundations, type and mark, components, screens, landing, motion — and they
are the reference for how something should look. The values are in
[`apps/web/app/styles/tokens.css`](apps/web/app/styles/tokens.css). This file says what the system is and why;
it does not repeat either.

## The idea

Empireo is a forge: someone who knows GitHub should read a brain's page without learning anything. So the
structure is the familiar one — where am I, what is this, its tabs, the content, the facts beside it — and what
is particular to a brain gets the emphasis: **two verdicts, always apart, each saying why** (ADR-0007).

The Comedy is in the name, the mark and the art. It is not in the words of the interface: no surface is named
after a sphere, no verse is quoted.

## Layout

- **Top bar** (56 px): the lockup, the search (inside a brain it searches that brain; elsewhere it opens the
  command palette), the language, the account.
- **Brain header**, on every page of a brain: owner / project / **name** as the page's h1, visibility, the tag
  being read, Install. Under it, line tabs with a single red indicator that travels to the current one.
- **`main.forge`**: a content column and a 312 px rail of metadata, 40 px apart (264 px and 28 px between 768
  and 1099 px). Variants: `norail`, `wide`, `narrow`, and `page` for pages outside a brain. Inside a brain a
  page's own title is an h2 (`.pagehead`).
- Content is capped at 1280 px; gutters scale with the window (`--gutter`, 16 to 80 px). Below 768 px the rail
  goes under the content and the tabs scroll sideways.
- **The landing and the sign-in** use one column of 1120 px with the same scaling gutters. Their type and
  spacing are fluid between a phone and 1440 px and never larger.

## Colour

The palette is measured from three images, not chosen (see `PRODUCT.md`, Brand Commitments), and its primitives
did not change. Components never name a primitive: they use the semantic layer, which carries shadcn's names
(`--background`, `--card`, `--primary`, `--border`, `--ring` …) plus Empireo's own.

- **Red is in three places**: the engravings on the landing, the sign-in and the close; the primary action; the
  current tab (the landing's example tabs included). The mark's apex and the focus ring are red too. Nothing
  else is red unless it failed.
- **The primary action is the darker red with paper type** (`--primary`, never the bright vermilion as a
  ground). A view carries one.
- **Links are paper white with an underline**, not red. The underline is quiet (`--border-strong`) and takes
  the text's colour on hover.
- **Verdigris and ochre mean a verdict and nothing else**: `--verdict-ok`, `--verdict-warn`, `--verdict-bad`,
  each with its `-bg` and `-border`. Integrity and authenticity are two stamps, never one badge and never one
  colour for both.
- The chart colours (`--chart-1` to `--chart-5`, the module swatches) run from paper to grey. None is red.
- One theme, dark.

## Type

Geist for everything, Geist Mono for code, digests, fingerprints, commands and counts. Both are served by
`next/font`. There is one plain voice at three sizes — a title, a heading inside a page, a label — all in
sentence case. Nothing is condensed and nothing is set in capitals.

- **Landing headline**: weight 600, 44 to 68 px, tight (1.02, −0.035em), balanced.
- **Titles** (a page's title, the brain's name): weight 600, −0.022em, line height 1.15; 26 px for a page title,
  32 px on a block or a standalone page, 22 px for the brain's name in its header.
- **Headings inside a page**: weight 600, 18 px, −0.012em, line height 1.25; 20 px for a result's or a proposal's title
  on a desktop.
- **Text**: 15 px on 1.5, weight 400. A page's description is 16 to 17 px; a block's statement is 20 px.
- **Labels** (section heads in the rail, table heads, the names of the verdicts): 13 px, weight 500, muted, no
  tracking. Sentence case comes from the words; CSS only capitalises the first letter.
- **The scale**: 12, 13, 14, 15, 16, 17, 18, 20, 22, 26, 30, 32 and 36 px for every fixed size. Only the
  landing is fluid: its headline, its section titles, the closing one and the lede under the headline. Rows, buttons
  and notes beside a control are 14 px; 12 px is for counts, key hints, initials and origins. A new size is a new line
  in the frontmatter.
- **Mono**: 0.86em of its context, tabular numerals. A digest's short prefix is paper white at weight 500.

## Shape

- Black is for masks and shadows, never for a surface or text.
- Radii are 4, 6, 8 and 12 px (`--radius-sm`, `-md`, `-lg`, `-2xl`): 4 for the focus ring and the smallest
  targets; 6 for controls (buttons, inputs, the command row, menu items, notices); 8 for boxes, menus, popovers
  and toasts; 12 for dialogs, the command palette and the landing's panels (the example, the host list, the
  pricing tiers).
- **A verdict seal is a pill with the verdict's background**, the same shape as a chip (999 px, 1 px border in
  the verdict's border colour). A verdict that was not pronounced is a dashed, empty pill.
- Structure is drawn with 1 px lines: `--border` between and around things, `--border-strong` on controls and
  on anything that floats. A dashed line means there is nothing here yet.
- **Flat surfaces have no shadow.** Only what floats over the page has one: menus, popovers and toasts
  (`--shadow-pop`), dialogs and the command palette (`--shadow-dialog`), the tooltip.

## The mark

Ten points in a triangle, nine paper and one vermilion at the apex. Under 24 px it is drawn with six. As a
loader (`<Orbit>`) the red point goes to the centre and each row becomes a ring around it; the innermost turns
fastest.

The wordmark is live text beside the mark: "Empireo", with a capital E, Geist 600, paper white, at 0.7 of the
mark's side with −0.02em tracking. It is not red and it is not capitals. The name is written "Empireo" in prose
too; it is lowercase only in paths, package names and the domain, `empireo.studio`.

## Components

`apps/web/components/ui` holds the primitives in shadcn's shape (variants with cva, `cn`, Radix behind every
overlay): button, dialog, menu, tooltip, toast. Empireo's own parts sit beside them in `components/`: the two
stamps, the digest that copies itself, the command to paste, the history rail, the brain header and tabs, the
install status, the command palette, the rose.

**The look is in named classes**, carried from the design into `apps/web/app/styles/` inside Tailwind's
`components` layer: `.btn` and its modifiers, `.chip`, `.stamp`, `.tbl`, `.box`, `.field`, `.menu`, `.dialog`,
`.toast`, `.notice`, `.sk` … A component chooses among them. A Tailwind utility may adjust one instance and
wins by layer order; a new look is a new named class, drawn first.

- **Buttons** are 36 px high (28 small, 44 large), 14 px at weight 500, on a 6 px radius. The default is a grey
  step with a strong border; `primary` is the red one; `ghost`, `quiet`, `danger` and `link` are the others. A
  press gives a little (scale 0.97); disabled is 45 % opacity.
- **Chips** are 22 px pills on a hairline; `ok` and `warn` take a verdict's colours and are used for verdicts
  only. A count is a mono chip on a grey ground. On the landing a paper-filled chip (`.chip.host`, black type
  on paper white) marks what Empireo keeps.
- **Stamps** come in pairs: the verdict's name as a label, its seal, and the reason under both. Side by side on
  a desktop, one over the other on a phone.
- **Inputs** sit on the card ground with a hairline; hover strengthens the line, focus turns it red with a soft
  3 px ring; invalid takes the failure border; disabled is dashed.
- **Tabs** are 44 px line tabs; the current one is paper white over a 2 px red line.
- **A command** is one mono line on the page's black with its copy button; the copy turns into a check. It
  belongs to the app; the landing has none.
- **The example's tabs** (`.demotabs`, landing only) are plain text buttons, 14 px; the current one is paper
  white at weight 500 over a 2 px red underline.

## The landing

"Host your knowledge." The page has no command, no CLI and no link to documentation. In order:

- **Nav**: the lockup, a Pricing anchor, the language, Sign in, Create an account.
- **Hero**: a two-line headline, a lede and two buttons (Create an account, See pricing). Doré's rose is at the
  right, and its two paper figures stand on the top edge of the example panel. Under 768 px the rose moves
  below the panel.
- **The example panel**: a brain as the app shows one, `nordia / support / handbook`. It is invented and its
  caption says so; no name, digest or count in it belongs to a real brain. Its tabs are the page's one
  interaction: **Brain** (the two verdicts side by side and the modules), **History** (the snapshots), **A
  block** (one fact with its evidence). The tab writes `data-show` on the page's root and the stylesheet shows
  the matching view. Without a script the first tab and its view stay.
- **Three ways to host**: one bordered list of three rows. Each row has an engraving with no caption, a title
  and a sentence, and a two-row fact list (Brains, Runtime) where the paper-filled chip marks what Empireo
  keeps and a plain chip what stays with you.
- **Pricing**: three tiers in one bordered panel, divided by hairlines. No prices exist yet, so each tier shows
  a placeholder ("US$ —") with the chip "Price to be defined". No amount is invented.
- **A close** with the rose rising from the bottom, without its figures, and **a footer**.

## Art

Public domain, as SVG. **Doré's rose** (1868) is a part with states, and each state says something: whole on the
landing, the sign-in and the close; a dashed layout where a brain has nothing published; without its centre
where an address leads nowhere; printed out of register where a read failed.

On the landing, the sign-in and the close the rose is **printed in vermilion with the two figures in paper
white** (`.site .plate { --ink: var(--vermilion) }`). Everywhere else — the empty, missing and failed states —
the plate keeps its paper ink. The three **line engravings after Caravaggio** sit one in each row of the
landing's "Three ways to host", printed in vermilion through a CSS mask. Art never decorates a working screen.

In the landing's hero the rose is drawn by a fragment shader where WebGL is available: the same picture in the
same ink (the shader reads `--ink`), lit by a lamp that follows the pointer, with a slow wave of light and a few
sparks. One texture, one draw call, stopped off screen, one still frame under reduced motion. Without WebGL the
masked layers are the picture.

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

- The wordmark is live text; there is no outlined SVG lockup yet.
- The pricing tiers carry placeholders until the amounts are set.
- A light theme.
