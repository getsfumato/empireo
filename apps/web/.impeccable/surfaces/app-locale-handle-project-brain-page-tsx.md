---
version: 1
slug: "app-locale-handle-project-brain-page-tsx"
primary_target: "app/[locale]/[handle]/[project]/[brain]/page.tsx"
related_targets: []
---

# Surface brief: the brain repository (design/mocks, phase 2)

Scope: the ten POC surfaces (the CLI is the writer but the interface does not advertise it: commands appear only where a task needs one, never as the primary action) as static mocks under `design/mocks/{en,es}/`, published as one artifact. Visitor mode: Operate (the brain pages, projects, settings); Persuade for the landing only.

Audience and job: an author who just ran `vitruvio dist push` and wants to see what they published: what is in the brain, whether it verifies, who signed it, what changed, what others offer. Proof: the real `simulacion` brain (design/fixtures). Constraints: protocol words untranslated, en/es, standard web controls, no editing of knowledge in the browser.

Chosen direction: the glossed page (IMPECCABLE'S PICK over the roll's assignment). Memorable moment: a block shown as a text with its apparatus, evidence at the centre, provenance and signatures as gloss in the margins. Literary layer: a running head per surface naming the sphere (EMPIREO, STELLE FISSE, PRIMO MOBILE, GIOVE, MERCURIO, SOLE, LUNA, LA PORTA); no verses are quoted; tabs keep their technical names.

Unresolved: none for the mocks; the real app (phase 3+) copies these.

## Direction contract

THESIS: A brain is a text with its apparatus. Evidence sits at the centre of the page; everything derived from it, and everyone who wrote or signed it, is written around it in a smaller hand. It refuses the forge default, a file list with one green "verified" check.

OWN-WORLD: Oktubre leads. Ground is the cover's black (#131313) and its greys; text is its paper white (#e7ebe4) in three tiers; its red (#e52216) is committed at page scale: a 2px rule under the top bar, the active tab and the primary action as solid blocks of the cover's darker red (robe #bc2925) with paper type (black type on vermilion fell under 4.5:1 at tab size), the wordmark and the running-head sphere in red. Verdigris (#7d9177) and ochre (#ae8554) are the two verdict stamps only. Alegreya for reading text and gloss, Alegreya SC for running heads and labels, Alegreya Sans for chrome, Chivo Mono for digests. Hairline rules, dense two-column folios. Illustrations are original linocuts in SVG, two inks on black: one small motif per surface in the margin (rings, folio, sun, barque, key, flags); no hero plate.

STORY: The visitor sees the brain as a glossed text, believes each verdict because it is a separate stamp with its reason beside it, follows a claim to its evidence and its signer, and reviews an offered snapshot block by block before merging it in the CLI.

FIRST VIEWPORT (overview, 1440 wide): a slim top bar (wordmark, handle / project / brain, tag select, search, account). Under it the linocut motif and the running head "PARADISO · XXX · EMPIREO" in the left margin. The folio: centre column holds the brain title, description, the head snapshot as an entry (digest, date, parents), the two verdict stamps side by side with their reasons, and the five-module table (module, blocks, root, index). Right margin gloss: trust root summary with signer handles, the last three commits, tags and branches, and last, as a quiet row, the pull command. Tabs (Overview, Modules, Catalog, History, Trust, Proposals, Settings) sit between the top bar and the folio. No primary action on the overview: the page is for reading, and the CLI stays in the background (user instruction, 2026-10-22).

FORM: the glossed page, position 1 of the ordered list; seed key eaa25aa6; kind pick; code-led (no image generation in this harness).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
