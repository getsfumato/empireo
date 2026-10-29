---
target: brain overview page
total_score: 27
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 2
target_identity: "file:/Users/alexfiorenza/Documents/software_development/projects/sfumato/empireo/apps/web/app/[locale]/[handle]/[project]/[brain]/page.tsx"
target_fingerprint: "sha256:e773c4083c3d12e65214edcb247a2a7eea5b33a87439855699be51428b6b346b"
target_path: /Users/alexfiorenza/Documents/software_development/projects/sfumato/empireo/apps/web/app/[locale]/[handle]/[project]/[brain]/page.tsx
timestamp: 2026-10-29T12-41-28Z
slug: app-locale-handle-project-brain-page-tsx
---
Method: dual-agent (A: design review · B: detector + browser overlay)

## Design Health Score: 27/40 (Acceptable, upper edge)
| # | Heuristic | Score | Key issue |
|---|---|---|---|
| 1 | System status | 3 | "1 earlier snapshot carries a signature" leads nowhere; long "Reading the brain…" with no frame for the margin |
| 2 | Real world | 3 | "by contributor@…" next to "claimed afiorenza@…" with nothing linking declared author, key and signer |
| 3 | Control | 3 | read-only page, no traps |
| 4 | Consistency | 3 | one authenticity source for overview and Trust; inline styles remain (tags, latest) |
| 5 | Error prevention | 2 | sign+push joined by newline: the push runs even if the sign fails; commands overflow their box |
| 6 | Recognition | 3 | "who signed" means crossing seal, gloss and history |
| 7 | Efficiency | 2 | "/" is the only shortcut; no path to the signed snapshot |
| 8 | Minimalism | 3 | head line packs five facts; tags repeat the head label |
| 9 | Error recovery | 3 | the remedy names the cause and fills in the real key |
| 10 | Help | 2 | the seal gives no path to what trust root / scope / claimed mean |

## Priority issues
- [P1] Command rows overflow: the remedy's second line runs to the border; the gloss pull hides behind a horizontal scrollbar. .remedy/.cmd.stack grids lack minmax(0,1fr). → adapt
- [P1] "Who signed it" has no single answer: "by contributor@…" reads as signer; the unvouched note is hidden when unsigned; the claimedHint lives far from the seal. → clarify
- [P2] "1 earlier snapshot carries a signature" is a dead end: link to history#s-<digest> of the last signed snapshot. → clarify
- [P2] Remedy pushes without a signature if the sign fails: join with "&& \". → harden
- [P3] Protocol state and full digests only in title (no keyboard/touch); cursor: help promises hover on phones. → harden

## Detector
CLI: 0 findings. Overlay (en, es, trust): clipped-overflow-container on Clerk avatar (false positive); cramped-padding x3 on .chip.warn (.1rem vertical; marginal, real).

## Minor
List bullet + branch icon on tags; "latest · main" twice; Modules tab lands on semantic; es "rotación con govern" vs "rotación govern"; trust-root digest wraps on Trust gloss but not overview; Clerk avatar alt "'s logo"; Español link lacks hreflang/lang; every page title is just "empireo"; skeleton has no margin plate.
