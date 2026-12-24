# Runtime independence · milestone 0

[Decision](../adr/0013-runtime-boundary.md) · [Implementation tracker](https://github.com/getsfumato/empireo/issues/88)

Reviewed Empíreo 46fc540, Vitruvio 5b1fa10 (0.37.0) and PyBoltzmann 891edb4 (0.12.1).
At review time the platform required runtime 0.33.1 and SDK 0.11.0. The inventory below describes that baseline.

## Implementation status

The API and worker use the PyBoltzmann 0.14.0 release from PyPI. The standalone CI check starts the API and transfers a signed brain through a loopback OCI registry. Client compatibility runs separately.

Ranked search is disabled unless a digest-aware HTTPS endpoint and service token are configured. The platform gateway handles hosted search and draft job ownership. Live operation requires Vitruvio #150 and an isolated draft worker. Keep both endpoints disabled until their corresponding server capabilities are available. Signing stays local.

## Dependency inventory

| Current boundary | Migration target and regression check |
|---|---|
| Web project, settings and token screens | CLI examples are display text. Keep the web on Empíreo HTTP contracts. Build and browse without a runtime URL or package. Show unavailable search locally on that control. |
| API entry point and error handler | Imports VitruvioError and report_for at startup. Replace with platform error mapping for SDK failures and gateway responses. Keep public status codes and redact credentials. |
| Registry client factory | Replace runtime reference normalization, Docker isolation and ORAS logging helpers. Use a fresh SDK client per operation. Test parallel accounts, anonymous external reads, denied hosts and unchanged Docker config. |
| Registry notifications and metadata indexer | Already reads SDK descriptors, snapshots, history and signatures. Remove its indirect client dependency. Verify an OCI push refreshes metadata with the runtime offline. |
| Reader install, cache and background jobs | Replace generated vitruvio.toml, BrainService, InstallOps and RemoteOps injection with Brain.open, plan_pull and pull using the scoped client. Preserve the byte ceiling, digest lock, eviction and moved-tag refusal. Rebuild disposable caches from verified manifests. |
| Verification and trust | Use Brain.verify, trust_root, trust_pin, signatures, authenticate and audit_attribution. Test unsigned, invalid, authorized, offered and changed-referrer cases. Never infer signer authorization from integrity alone. |
| Blocks, content and media copy | Use snapshot().installed, module(kind).block_ids, resolve and verified canonical payloads. Preserve contains, offset, limit, ordering, missing-module semantics, Range responses and tombstones. The probe reads a small test blob. Production must stream large content. |
| Related records and catalog | Use provenance modules, stored evidence IDs, browse and catalog_path. Build a bounded reverse-reference index locally. Preserve count_exact and truncation. Verify catalog paths and cycles against current responses. No embeddings are required. |
| History | Brain.history lists resolvable retained snapshots. ancestry follows first parents and reachable_history includes merge parents. Keep head-first ordering, stable time/digest ties, rollback and missing records. Do not substitute a slice of retained history for an audit. See [SDK #78](https://github.com/gaussia-labs/pyboltzmann/issues/78). |
| Proposal worker | Replace install_ops.fetch and reconcile_ops with SDK fetch, reachable_history, plan_reconcile, authenticate with offered stance and resolve. Compare conflicts, removals and ancestry in an isolated workspace. Planning must leave the shared install unchanged. |
| Search and media enrichment | Move ranked retrieval and media annotations behind the private gateway. Translate the v1 evidence envelope to existing matches. Verify citations against the selected manifest. Never use search to authorize files. |
| Packaging, tests and infrastructure | Remove the API runtime dependency, nine editable source overrides, sibling Docker build contexts and mounts, wheel bundle and pin checks from the platform build. Regenerate the lock. Split the API CI job from the external CLI, slow upload and integration fixtures. Retain version checks in the client lane. |

## Verification evidence

- A process with Vitruvio imports blocked fails importing the current API at `vitruvio.kernel`.
  This is an isolation check, not a production outage.
- [SDK probe](../apps/api/spikes/structural_reader.py) passes in an isolated Python environment
  with zero Vitruvio packages. It uses synthetic data and a local OCI layout. It verifies module integrity,
  original bytes, a semantic-to-canonical link, the derivation record and history membership after transfer.
  It does not prove network authorization, complete reader parity or trusted authorship.
- 491 SDK tests passed with `python -m pytest -o addopts= -q` against the distribution, attribution,
  authenticity, blocks, branches, catalog, content, module, reconciliation, retention and oras_client
  test files in the SDK checkout. These are SDK tests only.

## Transition and review gates

1. Preserve #83's source and requester checks. Require attempt-safe writes and an explicit legacy recovery
   policy before changing planning adapters. Keep unverified rows private.
2. Keep #87's early session release. Treat the old runtime prefix fallback as transitional. Compare a
   large history with the SDK path and measure audit count, pool availability and unrelated reads.
   A runtime version bump alone cannot complete this milestone.
3. Repair #85's obsolete candidate overlays. Exercise a clean platform image with no Vitruvio checkout,
   installed packages or server. Run the signed client separately using verified artifacts. Test two
   accounts sharing a manifest, membership removal, token expiry and private content reads.
4. Refresh #86 after the harness work. Preserve the tag through blocks, citations and history. Test
   keyboard and mobile navigation with the runtime unreachable.
5. Enable #45 only after the manifest precondition, access isolation and unsigned draft controls pass.
   Verify unavailable, timeout and moved-tag responses. #46 uses the same routing for MCP. #55 adds
   execution capacity independently of the platform image.

**Exit gate for implementation** — CI builds the web, API and structural worker without any Vitruvio
packages or source tree. With the runtime stopped, authenticate, publish and pull via OCI, inspect a
private signed brain, browse its catalog and history, follow evidence, download a byte range, preview
a proposal and revoke access. Only ranked queries and ingestion become unavailable. Repeat with the
runtime enabled and compare structural responses. The runtime-contract job compares both modes on a private signed brain using the real SDK planner. It excludes only the installation update timestamp from the overview. The separate private-publishing job covers the standalone stack.
