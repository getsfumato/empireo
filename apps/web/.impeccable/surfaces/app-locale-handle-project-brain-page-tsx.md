---
version: 1
slug: "app-locale-handle-project-brain-page-tsx"
primary_target: "app/[locale]/[handle]/[project]/[brain]/page.tsx"
related_targets: []
---

# Surface brief: the brain repository (design/mocks, phase 2)

Scope: the ten POC surfaces as static mocks under `design/mocks/{en,es}/`, published as one artifact. Visitor mode: Operate (the brain pages, projects, settings); Persuade for the landing only.

Audience and job: an author who just ran `vitruvio dist push` and wants to see what they published: what is in the brain, whether it verifies, who signed it, what changed, what others offer. Proof: the real `simulacion` brain (design/fixtures). Constraints: protocol words untranslated, en/es, standard web controls, no editing of knowledge in the browser.

Chosen direction: the glossed page (IMPECCABLE'S PICK over the roll's assignment). Memorable moment: a block shown as a text with its apparatus, evidence at the centre, provenance and signatures as gloss in the margins. Literary layer: a running head per surface naming the sphere (EMPIREO, STELLE FISSE, PRIMO MOBILE, GIOVE, MERCURIO, SOLE, LUNA, LA PORTA) and one verse as a marginal epigraph; tabs keep their technical names.

Unresolved: none for the mocks; the real app (phase 3+) copies these.

## Direction contract

THESIS: A brain is a text with its apparatus. Evidence sits at the centre of the page; everything derived from it, and everyone who wrote or signed it, is written around it in a smaller hand. It refuses the forge default, a file list with one green "verified" check.

OWN-WORLD: Pitch ground (#14100d, black cloth) with parchment text in three tiers; vermilion (#e32418) is the rubricator's ink: one primary action per view, running-head marks, the wordmark; verdigris (#7d9177) and ochre (#ae8554) are the two verdict stamps and never fuse. Alegreya (Huerta Tipográfica, Buenos Aires) for reading text and gloss, Alegreya SC for running heads and table labels, Alegreya Sans for chrome, Chivo Mono for digests. Hairline rules, marginal numbers, dense two-column folios; Doré's concentric rings as a faint light field behind the running head.

STORY: The visitor sees the brain as a glossed text, believes each verdict because it is a separate stamp with its reason beside it, follows a claim to its evidence and its signer, and reviews an offered snapshot block by block before merging it in the CLI.

FIRST VIEWPORT (overview, 1440 wide): a slim top bar (wordmark, handle / project / brain, tag select, search, account). Under it the running head "PARADISO · XXX · EMPIREO" and the epigraph in the left margin. The folio: centre column holds the brain title, description, the head snapshot as an entry (digest, date, parents), the two verdict stamps side by side with their reasons, and the five-module table (module, blocks, root, index). Right margin gloss: trust root summary with signer handles, the last three commits, tags and branches, the pull command. Tabs (Overview, Modules, Catalog, History, Trust, Proposals, Settings) sit between the top bar and the folio. Primary action: the vermilion "Copy pull command".

FORM: the glossed page, position 1 of the ordered list; seed key eaa25aa6; kind pick; code-led (no image generation in this harness).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
