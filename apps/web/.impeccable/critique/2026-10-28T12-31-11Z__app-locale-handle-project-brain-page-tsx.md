---
target: brain overview page
total_score: 26
max_score: 40
na_heuristics: 
p0_count: 1
p1_count: 2
target_identity: "file:/Users/alexfiorenza/Documents/software_development/projects/sfumato/empireo/apps/web/app/[locale]/[handle]/[project]/[brain]/page.tsx"
target_fingerprint: "sha256:71ff1399f497fcbea09275d764c0a59ac79e9a0361b5408864feac1cb586e153"
target_path: /Users/alexfiorenza/Documents/software_development/projects/sfumato/empireo/apps/web/app/[locale]/[handle]/[project]/[brain]/page.tsx
timestamp: 2026-10-28T12-31-11Z
slug: app-locale-handle-project-brain-page-tsx
---
Method: dual-agent (A: design review · B: detector + browser overlay). A saw the signed-in writer view in Chrome at 1279px (mobile not seen: resize failed); B injected the overlay on 4 views.

## Design Health Score
| # | Heuristic | Score | Key Issue |
|---|---|---|---|
| 1 | Visibility of System Status | 3 | 8-10 s load shows only hairline bones; "Reading the brain…" is screen-reader only |
| 2 | Match System / Real World | 3 | es: "ÍNTEGRO" translated next to raw "UNSIGNED" |
| 3 | User Control and Freedom | 3 | Digests copy but never lead to their snapshot |
| 4 | Consistency and Standards | 2 | Trust tab stamp still says "judged at install" while overview shows the deep diagnosis |
| 5 | Error Prevention | 2 | Remedy command breaks in zsh (<key> is a redirect), no --brain, bare dist push |
| 6 | Recognition Rather Than Recall | 3 | Page knows the only trust-root fingerprint but asks for <key> |
| 7 | Flexibility and Efficiency | 2 | Only "/" shortcut; no per-snapshot links |
| 8 | Aesthetic and Minimalist Design | 3 | "vector · hashing/bow" repeated; three messages say "not signed" |
| 9 | Error Recovery | 3 | Remedy right idea; emptyExternal "re-read from Settings" without link |
| 10 | Help and Documentation | 2 | No path from a verdict to vitruvio docs |
| Total | | 26/40 | Acceptable (up from 23) |

## Design Specificity Verdict
Specific: folio, rings plate, running head, two outlined stamps, gloss, mono digests, measured palette, no shadows. Weakest at the diagnosis area.
Detector: CLI 0 findings. Overlay: placeholder contrast 3.8:1 (browser default #757575 on --soot) in top-bar search and module filter — real; Clerk avatar clipped-overflow — false positive.

## Priority Issues
1. [P0] Remedy command fails when pasted (page.tsx:144): <key> is a shell redirect, no --brain, push lacks reference/tag. Build from data with the trust-root fingerprint and pull_reference/tag. /impeccable clarify
2. [P1] Verdicts disagree: es translates "intact" but not "unsigned"; Trust tab shows index verdict while overview shows the installed one. Share one authenticity source in lib/brains.ts; decide seal language. /impeccable clarify
3. [P1] Loading mute and slow: visible "Reading the brain…"; drop the pulse (Copied Rule); parallelise layout/page fetches. /impeccable optimize
4. [P2] Diagnosis breaks rules: .note italic (only the stamp reason may be), Cinder edge vs Ash records, three messages repeat "not signed". /impeccable distill
5. [P2] Head digest is a dead end; Latest rows wrap "unsigned · head". Link digests to history, keep copy secondary. /impeccable layout

## Persona Red Flags
- Alex: no snapshot links, Modules count is blocks and lands on semantic, gloss repeated per tab.
- Sam: two buttons named just "Copy"; digests announce 71-char hashes; stamps lack label-value grouping; placeholder contrast 3.8:1.
- Maintainer after push: blank skeleton, broken remedy, own key "claimed", contributor@example.org as author with no explanation.

## Minor Observations
- Stamp align-items center misaligns seals; copy timeout 1600ms vs 1400ms in DESIGN.md.
- es "padres" vs "parents" in historyLede; pull command breaks mid-word; owner crumb not a link; "unknown" in ochre.
- Trust gloss lost "revision · govern quorum" vs mock.

## Questions to Consider
- If the page cannot produce a command that runs, should it show one at all?
- Are "intact" and "unsigned" protocol words?
- Is the overview for the maintainer or the reader?
