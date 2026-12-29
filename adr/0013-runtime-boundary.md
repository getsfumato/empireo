# ADR-0013 — Structural reads and optional knowledge execution

**Status** — Proposed for review. Implementation is tracked in [#88](https://github.com/getsfumato/empireo/issues/88).
This decision changes the engine behind the deep reader in ADR-0005 and the injection mechanism
in ADR-0004. Their cache and credential isolation requirements remain in force.

## Context

Empíreo currently imports the runtime during API startup and builds it into the platform image.
As a result a missing search dependency can prevent even account management from starting.
The web already calls Empíreo. Displaying a client command is independent of running that client.

## Decision

Empíreo owns identities, projects, policy, registry authorization, storage, jobs, presentation and API
compatibility. The platform API and structural workers must build and run with a released PyBoltzmann
SDK, with no Vitruvio distribution, source checkout, model or service. Next.js and MCP use the same
authorized platform operations. Neither receives runtime credentials or connects directly to the engine.

| Operation | Execution |
|---|---|
| Projects, access, metadata, tags, registry grants | Empíreo with PostgreSQL and Distribution |
| OCI push, pull, install, content, integrity, signatures, trust and attribution | Public SDK operations and request-scoped registry clients |
| Module enumeration, literal list filters, block resolution, evidence links, provenance, catalog, history | SDK-backed structural reader with disposable indexes |
| Proposal state and authorization, containment and reconciliation preview | Empíreo policy plus SDK planning on isolated copies |
| Ranked lexical, semantic and hybrid search, explanation, extraction, OCR, transcription and ingestion | Optional Vitruvio Server via the private gateway |

A stored edge is a structural read. Inferring a new relationship or ranking passages is a knowledge
operation. The distinction applies regardless of transport. Human signatures remain local.

### Structural path

1. Authorize the current principal against the requested brain and action before cache lookup.
   Resolve the selected tag to an immutable manifest. Verify the installed snapshot against that
   manifest. A manifest digest, a snapshot digest and a block ID identify different objects.
2. Keep notification-driven metadata reads cheap. For deep reads reuse validated content by digest.
   Keep permissions, credentials and policy verdicts request-specific. Resolve blob membership through
   a visible canonical block before serving bytes, including ranges. Recheck access before returning
   delayed results. Never restore access by repository name after deletion.
3. Maintain a rebuildable per-snapshot projection for paging and reverse references. Verify returned
   members using the SDK. Keep missing provenance, incomplete counts and unavailable history explicit.
   Preserve integrity, authorization and attribution as distinct verdicts.
4. Keep slow SDK calls and network I/O outside database transactions. Run blocking reads in bounded
   workers. A proposal job carries immutable source and target identities plus an attempt ID. Recheck
   the attempt and both permissions before committing success or failure.

### Knowledge gateway contract

The existing web search route stays stable. Its adapter and MCP share the gateway policy from #45.
The following are proposed upstream mappings. They are not a generic pass-through proxy.

| Gateway | Private runtime | Expected result |
|---|---|---|
| POST /runtime/v1/search | POST /v1/search | Evidence, warnings, actual embedding metadata and optional media |
| POST /runtime/v1/explain | POST /v1/explain | Query plan and warnings |
| POST /runtime/v1/ingestions | POST /v1/ingestions | 202 with platform job ID for an unsigned draft |
| GET /runtime/v1/ingestions/{id} | GET /v1/ingestions/{job_id} | Status after checking job ownership and current access |

The caller provides a platform brain reference, optional tag and operation parameters. The gateway
chooses the repository, defaults the tag, checks rights and quotas and sets the actor and approved
model profile. Never forward arbitrary runtime config, upstream URLs or caller-supplied registry headers.
Use the configured service bearer and a separate short-lived repository-scoped pull credential in
`X-Registry-Authorization`. Reauthorize queued work and reacquire credentials on expiry. A draft write
requires a separate restricted destination. Never supply signing keys or main publication rights.

Require `brain.expected_manifest_digest` alongside repository and tag on the private request
([Vitruvio #150](https://github.com/getsfumato/vitruvio/issues/150)). Verify the returned manifest
before exposing results. Moved tags require a fresh resolution and authorization (409 MANIFEST_CHANGED).
Keep the capability disabled for incompatible runtimes. Never silently downgrade the pin. Use the
existing concealment policy for unauthorized resources. Missing runtime returns 503 RUNTIME_UNAVAILABLE,
timeout returns 504, and these failures stay local to the affected operation. Never retry a submitted
ingestion blindly. Preserve request IDs and sanitized outcome metrics without tokens or source content.

## Consequences and alternatives

The SDK must expose sufficient read primitives. Track missing protocol capabilities upstream.
Keep presentation, pagination policy and permission checks here. Reimplementing signature validation
would create competing trust decisions. Importing private runtime operations would keep deployment
versions coupled. Sending structural reads through the gateway would make browsing depend on its uptime.

Roll out behind separate structural and execution checks. Compare responses on pinned fixtures before
switching. Preserve existing routes and response shapes. If parity fails, keep the existing release
while fixing the adapter. Once migrated, disable failing knowledge operations independently.
See the [audit and migration gates](../docs/runtime-independence.md).

## Milestone 2.1 decision

Both read mappings above share the same authorization and manifest checks
with their reader routes. Close the database session before delegation and
resolve the original route again before returning or accounting for a read.
The query service selects an operator-approved embedding profile from the
verified snapshot. [Hosted reads](../docs/runtime-contract.md) specifies
the response, configuration and usage contract. Draft dispatch stays disabled
unless it is configured, and publishes as [ADR-0019](0019-draft-repositories.md) says.
