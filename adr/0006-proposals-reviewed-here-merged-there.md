# ADR-0006: Knowledge proposals are reviewed on the web and merged with the CLI

**Decision status:** Accepted, 2026-10-21.

## Context

Brains change by snapshots that the protocol reconciles (`reconcile plan`, `merge`, `rebase`, `squash`), and a
merged snapshot is only authorized if someone with the right key signs it. Contributors need a way to offer
knowledge to a brain they cannot push to, and maintainers need to see what an offer would do before they take it.

## Decision

- **A proposal is** a target brain and branch plus an offered snapshot: a repository and tag the contributor
  published in their own namespace.
- **empireo plans it on a workspace copy** of the target's install: `fetch` with reconciliation off brings the
  offered history and its signatures beside the target's, `reconcile plan` reports the ancestor, the changes per
  module, a verdict per incoming block and what each strategy keeps, and `auth_status(offered=True)` judges the
  offer as an offer (an unlisted key is attributable, not an impersonation).
- **The merge happens in the maintainer's CLI.** The page prints the exact commands. When an indexed head's history
  contains the offered snapshot, the proposal is marked merged. States: open, planning, planned, blocked, failed,
  merged, closed.

## Consequences

- Private keys never leave the people who sign; the web never writes a brain.
- The shared install is never modified by planning; each proposal has its own copy.
- Merging takes one terminal session that the page spells out. A web-side merge would need a web signing flow.

## What was rejected

- **Merge from the web.** It needs either empireo holding keys or an in-browser signing flow; both are out of scope
  for the POC and the first is out of scope for good.
- **Proposals from `br.*` tags in the target repository for everyone.** The registry token cannot limit `push` to a
  tag prefix, so only owners and maintainers could use it.
