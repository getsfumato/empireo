---
target: brain overview page
total_score: 23
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 2
target_identity: "file:/Users/alexfiorenza/Documents/software_development/projects/sfumato/empireo/apps/web/app/[locale]/[handle]/[project]/[brain]/page.tsx"
target_fingerprint: "sha256:843bbf070791ba6c4a384d55c290f298b1053e680b484144e117e5640165de56"
target_path: /Users/alexfiorenza/Documents/software_development/projects/sfumato/empireo/apps/web/app/[locale]/[handle]/[project]/[brain]/page.tsx
timestamp: 2026-10-23T18-00-23Z
slug: app-locale-handle-project-brain-page-tsx
---
Method: dual-agent (A: design review · B: detector). Browser inspection unavailable in both: Chrome extension not connected. A reviewed source plus server-rendered HTML; B ran the CLI detector only, no overlay.

## Design Health Score
| # | Heuristic | Score | Key Issue |
|---|---|---|---|
| 1 | Visibility of System Status | 3 | No loading.tsx under [brain]; "Copied" not announced |
| 2 | Match System / Real World | 3 | "Travelling index", "vector · hashing/bow" opaque; Modules tab count is a block count |
| 3 | User Control and Freedom | 2 | No tag switch on the overview; Modules tab jumps to semantic |
| 4 | Consistency and Standards | 2 | Drift from mock (no crumbs, no motif); es tabs half translated; ochre on non-verdict states; wrong cantos |
| 5 | Error Prevention | 3 | Read-only, verdicts never fused |
| 6 | Recognition Rather Than Recall | 2 | Full digests only in title tooltips; owner handle absent |
| 7 | Flexibility and Efficiency | 2 | No "/" search shortcut, no copy on digests/fingerprints |
| 8 | Aesthetic and Minimalist Design | 3 | Restrained; noise from "Proposals 0", six scope chips, duplicate "Trust ›" link |
| 9 | Error Recovery | 1 | "unsigned" gives no cause or remedy; no error.tsx; "Install failed: ?" possible |
| 10 | Help and Documentation | 2 | Module descriptions help; nothing explains verdicts |
| Total | | 23/40 | Acceptable |

## Design Specificity Verdict
Mostly specific to empireo (two outlined verdict stamps, module descriptions in the brain's words, Merkle roots, running head, gloss ordered trust root → latest → tags → pull). The signature elements from the approved mock did not ship: no linocut motif (.motif-wrap unused), no crumbs/tag select in TopBar, search moved to an underbar. Below 980px the running head becomes an eyebrow over the h1.
Detector: 8 advisory findings, all false positives. 7 font sizes (.88, 1.15, 1.25, 1.35rem) documented in DESIGN.md prose but missing from frontmatter typography; 1 #000 inside a mask-image gradient (alpha mask, not visible colour).

## Priority Issues
1. [P1] "unsigned" + own key "claimed" is a dead end for the owner (page.tsx:94,102; TrustGloss.tsx:27). Fix: diagnostic reason; owner-only hint to register the key in Settings › SSH keys. Command: /impeccable clarify
2. [P1] Mock signature elements missing: crumbs + tag select in TopBar, linocut motif in .margin, h1 should be brain name only (page.tsx:48-51 inline style). Command: /impeccable layout
3. [P2] Ochre/verdigris used for non-verdict states: .installrow (globals.css:266) ochre, .once (globals.css:258) verdigris. Breaks Two Verdicts. Command: /impeccable colorize (quieter)
4. [P2] Missing states: no loading.tsx / error.tsx under [brain]; pull command shown when !head; .empty dashed box violates One Edge. Command: /impeccable harden
5. [P2] Accessibility: no h2/caption in main column, digests only in title, CopyCommand lacks aria-live, BrainTabs aria-label hard-coded "brain", no skip link, hard-coded "digest" in TrustGloss. Command: /impeccable audit

## Persona Red Flags
- Alex: no tag switch, no digest copy, no "/" shortcut, owner handle hidden.
- Sam: three chrome bands, no skip link, no h2, h1 contains a link, "Copied" silent, digests unreachable by keyboard. Focus ring is good.
- facultad maintainer after push: head doesn't show who pushed or when relative to now; own key "claimed", head "unsigned", no remedy.

## Minor Observations
- Wrong cantos: modules "INFERNO · XXVI · STELLE FISSE", history "XXXIII · PRIMO MOBILE", block "INFERNO · V", search "PARADISO · IV" without sphere.
- es: Overview/History/Trust/Proposals untranslated; "parents", "hashea".
- "blocks" header lowercase beside "Module"; "Proposals 0" pill; getBrain called in layout and page.
- Underbar search full-width on phones pushes the h1 down.

## Questions to Consider
- Should authenticity come first when it is the verdict the author can act on?
- Should the overview show the brain's knowledge rather than a 4-column digest table?
- Is withholding a known verdict cause restraint or abdication?
