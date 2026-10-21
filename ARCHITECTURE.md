# Architecture

empireo is three processes and a registry.

```
browser ──► apps/web (Next.js 16, i18n en/es, plain CSS tokens)
                │  /api/* (same-origin proxy)
                ▼
            apps/api (FastAPI, uv, Python 3.11)
             ├─ auth: Clerk sessions verified by JWKS · personal access tokens for the registry
             ├─ registry_token: GET /v2/token → JWT (EdDSA, published in a JWKS) scoped by visibility and membership
             ├─ registry_events: POST /hooks/registry ← push notifications from the registry
             ├─ brains/reader: pyboltzmann for the cheap read (manifest, snapshot, referrers, tags);
             │                 vitruvio.runtime.BrainService over a cached install for everything else
             ├─ proposals, projects, ssh_keys, users
             └─ jobs: arq on redis (install, index, reconcile plan)
                │                      │
      Postgres 16                 registry (CNCF distribution v3; auth.token → the API; filesystem storage)
                                       ▲
                       the user's vitruvio CLI: registry login with a PAT, dist push / pull / fetch
```

## The registry is dumb; empireo decides

`registry:3` is configured with `auth.token`: every request carries a bearer token the API minted at
`GET /v2/token`. The API authenticates the caller (Basic: handle + personal access token, or anonymous), reads the
brain's visibility and the caller's project role, and issues a token whose `access[]` lists only the permitted
actions. Public brain: anonymous `pull`. Private brain: `pull` for members. `push`: owner or maintainer. The
registry verifies the signature against `infra/certs/jwks.json` and never calls back.

Pushes are reported through `notifications.endpoints` to `POST /hooks/registry`, deduplicated by event id, and
indexed by a job: tag → manifest digest → snapshot, trust root, signatures (the signature manifests are OCI
referrers of the brain manifest, so they arrive as their own push events).

## Reading a brain

Two levels. The cheap one needs no install: `OrasRegistryClient.resolve` gives the manifest and its
`ai.gaussia.boltzmann.*` annotations, `pull_blob` of the config gives the snapshot document (modules, roots,
counts, parents, trust root), `referrers` gives the signatures, `list_tags` the branches. That is enough for the
repository page and it is what the webhook indexes into Postgres.

The deep one installs the artifact into an OCI layout under `EMPIREO_CACHE/<sha256(repo)[:16]>/<manifest hex>/`
and drives `vitruvio.runtime.BrainService`: `verify`, `auth_status`, `auth_trust_root`, `history`, `blocks`,
`resolve`, `related`, `content`, `catalog_*`, `search`, and for proposals `fetch` + `reconcile_ops.plan`. Installs
are keyed by manifest digest, created by the job worker only, one at a time per digest, and evicted LRU.

Three rules keep this safe in a multi-tenant process:

1. **Never call `OrasRegistryClient.login()`.** ORAS's login path writes the credential into `~/.docker/config.json`.
   The API builds `oras.provider.Registry(auth_backend="token")`, sets `set_basic_auth` (external registries,
   per-user stored credential) or `set_token_auth` (its own registry, a self-minted service token), wraps it in
   `OrasRegistryClient(registry=...)`, and hands it to the runtime through `EmpireoRemoteOps` (a `RemoteOps`
   subclass whose `_client` returns the injected client). `apps/api/spikes/pull_external.py` proves the path.
2. **Never set `VITRUVIO_REGISTRY_*` / `DOCKER_*` in the process.** `empireo_api.settings.scrub_environment`
   removes them at startup; a credential is only ever offered to the host a specific request is entitled to, and
   external hosts are allow-listed (`EMPIREO_EXTERNAL_REGISTRY_HOSTS`).
3. **All `BrainService` ops are synchronous** and the transport blocks: call them with `asyncio.to_thread`, never
   the `*_async` variants, exactly as `vitruvio-server` does.

## Vocabulary

| Protocol / vitruvio | In empireo |
|---|---|
| OCI repository + tag | brain + branch/tag (`main` ↔ `latest`, branch `x` ↔ `br.x`, anything else is a release) |
| snapshot (digest, `parents[]`, trust root) | commit; history is a hash-linked DAG |
| module (canonical, episodic, semantic, procedural, provenance) | top-level folder, each with its Merkle root |
| block | file; canonical blocks are evidence, the rest is derived knowledge |
| integrity (`verify`) and authenticity (`auth status`) | two badges, always separate |
| trust root key / signature record | "signed by @handle" when the fingerprint matches a registered SSH key |
| offered snapshot + `reconcile plan` | knowledge pull request (reviewed here, merged with the CLI) |

See `docs/der.md` for the data model and `adr/` for the decisions.
