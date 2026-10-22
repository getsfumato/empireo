# empireo mocks (phase 2)

Ten surfaces of the POC, generated from the real `simulacion` brain in `../fixtures/simulacion/` and published as
one artifact. Nothing here is product code: the Next.js app in `apps/web` copies these pages, it does not import
them.

```
build.py          the generator: fixtures in, HTML out. Run `python3 design/mocks/build.py`.
linocut.py        the illustrations: original linocuts as seeded SVG (hero crowd under red flags, one motif per surface)
index.html        the hub (a fragment: the artifact publisher wraps it in the document skeleton)
en/*.html         landing, projects, brain (overview), blocks, block, catalog, history, trust, proposal, settings
es/*.html         the same ten in Spanish; protocol terms stay in English
```

What is real: every digest, title, detail, verdict, signature, key, scope, date and count comes from `vitruvio --json`
envelopes captured on 2026-10-21. What is invented: the proposal page (an offered snapshot from a second account),
which says so on the page, and the two personal access tokens on the settings page.

Direction: "the glossed page", Oktubre-led palette (`apps/web/.impeccable/surfaces/`). Tokens and rules: `DESIGN.md` at the repository
root. Fonts come from Google Fonts (Alegreya, Alegreya SC, Alegreya Sans, Chivo Mono).
