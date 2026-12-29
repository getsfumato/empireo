# ADR-0004: Registry clients are built per call, and never by `login()`

**Decision status:** Accepted, 2026-10-21.

## Context

The API reads brains from its own registry and from registries it does not operate (Docker Hub, GHCR), on behalf
of different users, in one process. vitruvio's runtime builds its registry client through
`OrasRegistryClient.login()`, and ORAS's login writes the credential into `~/.docker/config.json`. The runtime
also reads `VITRUVIO_REGISTRY_*` from the environment. Both are process-global: in a multi-tenant API, one user's
credential would reach another user's request.

## Decision

- **One factory:** `brains.clients.access_for` is the only place a registry client is built. For the hosted
  registry it mints a pull token for exactly that repository and uses `set_token_auth`; for an external brain it
  uses `set_basic_auth` with the linker's stored credential, or nothing.
- **The client reaches the runtime by injection.** `EmpireoRemoteOps` subclasses `RemoteOps` and returns the
  injected client from `_client`; it is assigned to the install operations of each `BrainService`, which is
  the path both the install's pull and a proposal's fetch take.
- **`login()` is never called, and `VITRUVIO_REGISTRY_*` and `DOCKER_*` are scrubbed** from the environment at
  startup.
- **External credentials are MultiFernet-encrypted** (`EMPIREO_CREDENTIAL_KEYS`, with `EMPIREO_CREDENTIAL_KEY` still
  accepted), never returned by the API, and offered only to the host they were saved for. The host must be on
  `EMPIREO_EXTERNAL_REGISTRY_HOSTS`, or a public HTTPS name that passes the SSRF guard when custom registries are
  enabled. A host typed into a form never receives a stored credential.
- **Runtime calls are synchronous**, so they run in `asyncio.to_thread`.

## Consequences

- The subclass depends on a private method of the runtime. The clean fix is a `client=` argument on the runtime's
  remote operations, to be proposed upstream; `apps/api/spikes/pull_external.py` guards the current path.
- Adding a new external registry is a settings change, not a code change, and an explicit one.

## What was rejected

- **A `vitruvio-server` sidecar per request.** It has no authentication or tenancy of its own, and credentials
  would still have to cross a process boundary per user.
- **Temporary `DOCKER_CONFIG` directories per request.** Still process-global through the environment, and racy
  under concurrency.
