# ADR-0005: Read cheaply from the registry; install only to read deeply

**Decision status:** Accepted, 2026-10-21.

## Context

A repository page needs the head, the modules with their counts and Merkle roots, the trust root, the signatures
and the history. Blocks, provenance, the catalog and search need the brain's content. Installing a brain costs
its full size in bandwidth and disk, and most visits only need the first list.

## Decision

- **The cheap index** reads, without installing: the manifest and its annotations, the snapshot document that is
  its config, the history layer when it travels, the tags, and the signature referrers, each verified over the
  snapshot it names. It runs on every registry notification (or a manual re-read for external brains), is
  serialized per repository, and fills `brain_heads`, `snapshots`, `signatures` and `trust_root_keys`.
- **The deep reader** installs a brain keyed by its manifest digest under `EMPIREO_CACHE`, with a disposable
  `vitruvio.toml`, verifies the tag did not move during the pull, then runs `verify`, `auth_status` and
  `auth_attribution` and warms the browse index. Every deep page is a `BrainService` operation on that install.
  One install per digest at a time; installs are refused above `EMPIREO_MAX_BRAIN_BYTES`.
- **Integrity is never claimed from the registry alone.** Until an install recomputes it, the page says
  "unverified".

## Consequences

- Repository pages are fast and cheap even for brains nobody has opened.
- The first deep visit to a new head waits for an install; the page shows its progress and refreshes when ready.
- The index's authenticity is provisional (scopes and quorum are judged at install); the deep verdict replaces it.
- One install per digest at a time is held with a Redis lock in the arq worker, not an in-process lock.

## What was rejected

- **Install on push.** Every push of every brain would cost a full download, including brains nobody reads.
- **Reimplementing the reads over raw OCI.** The runtime already knows how to verify, browse and search; empireo
  would drift from what the CLI prints.
