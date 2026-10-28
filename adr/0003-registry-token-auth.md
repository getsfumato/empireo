# ADR-0003: A dumb registry with token auth delegated to empireo

**Decision status:** Accepted, 2026-10-21.

## Context

`vitruvio dist push` and `dist pull` speak OCI distribution. empireo has to host brains without changing the CLI,
and visibility (public, private) and roles (owner, maintainer, reader) live in empireo's database and change at
any time.

## Decision

- **CNCF distribution (`registry:3`) with `auth.token`.** The realm is the API's `GET /v2/token`. The API
  authenticates the caller (Basic: handle + PAT, or anonymous), reads the brain's visibility and the caller's role,
  and mints a short-lived EdDSA JWT whose `access[]` holds only the permitted actions. The registry verifies the
  signature against a JWKS file with a fixed `kid` and never calls back.
- **Rules:** public brain, anonymous `pull`; private brain, `pull` for members; `push` for owner and maintainer.
- **Pushes are reported** through the registry's `notifications.endpoints` to `POST /hooks/registry` (shared secret,
  deduplicated by event id), which feeds the index.
- **Contributors never push to someone else's repository.** The token cannot restrict `push` by tag, so a
  proposal is published in the contributor's own namespace (ADR-0006).

## Consequences

- Visibility is dynamic: making a brain private cuts anonymous pulls on the next token, with no registry restart.
- The registry needs the API to mint tokens; if the API is down, nothing can push or pull.
- The JWKS is generated per environment (`infra/scripts/gen-dev-keys.sh`) and never committed.

## What was rejected

- **`rootcertbundle` instead of `jwks`.** It forces the libtrust-style `kid` derivation; `jwks` lets the key id be
  ours.
- **Basic auth in front of the registry (htpasswd or a proxy).** Static users cannot express per-repository
  visibility and membership.
- **A registry of our own.** distribution already implements the protocol, storage drivers and notifications.
