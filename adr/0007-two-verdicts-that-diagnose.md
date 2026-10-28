# ADR-0007: Two verdicts, always apart, and each one says why

**Decision status:** Accepted, 2026-10-28 (the two stamps since 2026-10-21; the diagnostic reasons since the
phase 8 critique).

## Context

The protocol answers two different questions about a snapshot. Integrity: are these bytes the snapshot (every
block hashes to its id, every module recomputes to its root)? Authenticity: who stands behind it, judged against
the trust root that travels inside it (`authorized`, `unsigned`, `attributable`, `unauthorized`)? A brain is often
intact and unsigned at once. A single "verified" badge cannot say that.

## Decision

- **Two stamps, side by side, never merged:** each an outline with its verdict and a reason beside it. Verdigris
  and ochre are reserved for verdicts and nothing else.
- **The reason diagnoses, it does not describe.** An unsigned head says it was pushed without a signature and
  counts the earlier snapshots that are signed. Attributable names the signer and says the trust root does not
  hold the key. Unauthorized names the missing scope. To owners and maintainers the page adds what to do.
- **Declared actors are shown, and flagged** when no signing key vouches for them (`attribution_unverified`).
- **A trust-root key reads as "claimed"** until an empireo user registers it; maintainers are told how it becomes a
  handle.

## Consequences

- The overview, history, trust page and proposals all use the same vocabulary as `vitruvio auth status`.
- Every verdict the page shows is one the CLI would print for the same snapshot.

## What was rejected

- **A combined trust score or a single badge.** It hides the most common state and the one the author can act on.
- **Translating the authenticity states.** They are protocol terms; the reasons around them are translated.
