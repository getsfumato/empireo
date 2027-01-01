# Architecture

> For the proposed separation of structural reads and knowledge execution, see [ADR-0013](adr/0013-runtime-boundary.md). This page describes the current deployment.

empireo is three processes and a registry.

```
browser ──► apps/web (Next.js 16, i18n en/es, Tailwind + shadcn/ui)
                │  /api/* (same-origin proxy)
                ▼
            apps/api (FastAPI, uv, Python 3.11)
             ├─ auth: Clerk sessions verified by JWKS · personal access tokens for the registry
             ├─ registry_token: GET /v2/token → JWT (EdDSA, published in a JWKS) scoped by visibility and membership
             ├─ registry_events: POST /hooks/registry ← push notifications from the registry
             │                 POST /api/webhooks/registry/{brain_id} ← Harbor and HMAC hints for linked brains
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

## Identity is Clerk's; the handle is ours

Nobody signs in to empireo: they sign in to Clerk (GitHub, Google, passkeys) inside the web app, and what reaches
the API is Clerk's session JWT. Same-origin calls carry it in the `__session` cookie through the Next rewrite of
`/api/*`; server components call the API directly with `Authorization: Bearer` and the token `auth().getToken()`
minted for the request. The API verifies the token itself (`empireo_api.auth.clerk`): RS256 against the
instance's JWKS, cached and refetched at most once per 30 seconds, with one in-flight refresh even when the
cache is empty; a failed or malformed refresh keeps serving the cached keys; issuer = the Frontend API URL
derived from the publishable key; `azp` must be one of `EMPIREO_CLERK_AUTHORIZED_PARTIES`. No request to Clerk
is made on the hot path.

The `users` row is created by Clerk's webhook (`POST /hooks/clerk`, Svix-signed: `user.created|updated|deleted`)
or, when a session arrives first, from the Backend API on first sight. Clerk keeps email, name, avatar and the
GitHub login; empireo keeps what the protocol needs: the **handle** (chosen once at onboarding, a valid OCI path
component, the registry namespace and the trust-root subject `empireo.studio/<handle>`), the **SSH public keys**
(fingerprinted exactly as `ssh-keygen -l -E sha256`, so a trust root or a signature that names one of them can
say `@handle`), and the **personal access tokens** the CLI presents to the registry as a password (shown once,
stored as a SHA-256; `tokens.service.verify_basic` is what `/v2/token` calls).

### The cheap index

Nothing is installed to show a repository page. When the registry reports a manifest push (`POST /hooks/registry`,
one notification per manifest: the brain's and each signature referrer's) or a member asks for a re-read, the API
mints itself a pull token for that repository and reads, per tag: the manifest (modules, block counts, Merkle
roots, protocol and schema versions), the snapshot document that is its config (parents, labels, the trust root),
the history layer when it travels (every snapshot document of the chain), and the signature manifests that refer
to the brain manifest, each record verified over the snapshot it names. `brain_heads`, `snapshots`, `signatures`
and `trust_root_keys` hold the result; fingerprints that match a verified SSH key resolve to a handle. The
head's authenticity as the index reads it is `authorized` when every signature over it verifies and names a key
the trust root lists, `unsigned` when none does, `unauthorized` otherwise; scopes and quorum are judged at install
(phase 5), and integrity is never claimed from the registry alone: the page says "unverified" until an install
recomputes it. Indexing is serialized per repository, because one push arrives as several notifications.
Pending tags for that repository are coalesced into one job: the union of named tags, or a full refresh when
any notification is a referrer or untagged. A full refresh also drops `brain_heads` whose tags the registry
no longer lists.

### External brains

A brain can live in a registry empireo does not operate (`provider = external`). By default the allow-list is
`EMPIREO_EXTERNAL_REGISTRY_HOSTS` (Docker Hub and GHCR); `EMPIREO_ALLOW_CUSTOM_EXTERNAL_REGISTRIES=true` also
accepts a public HTTPS hostname that passes the SSRF guard. First-class adapters cover Harbor (custom HTTPS
host, robot account, `/service/token`), Docker Hub (`auth.docker.io`, pull-rate 429 → `rate_limited`), GHCR
(`ghcr.io/token`) and Amazon ECR (IAM access key → `GetAuthorizationToken`, 12-hour Basic refresh). Harbor
custom domains use that same operator setting; a user-chosen `provider=harbor` label does not open a host.
ECR hosts are allowed by the documented registry hostname pattern. Both still pass the SSRF guard. Adding a
provider is one module, one `register()` call, and tests. Structural reads ask the adapter for
`registry_client_auth`, so ECR can exchange IAM keys without a branch in the client builder. It is linked, not pushed: the repository is
registered under a project, the index reads it where it is, installs pull from there, and pushes keep going there
from the author's own CLI. Those registries do not notify empireo's hosted hook. The worker polls each linked
brain with a conditional `HEAD` (`If-None-Match`) through the provider adapter, backs off on 401, 429 and
transient failures, and reindexes only when the manifest digest changed. A project member can also register
`POST /api/webhooks/registry/{brain_id}`: Harbor sends its configured `Authorization` header verbatim (it does
not HMAC-sign the body); CI uses HMAC-SHA256. The delivery is a trigger to re-check the registry, never a
trusted digest, and a failed enqueue leaves `sync_pending` so the poller retries. Manual re-read stays on the
brain page. A linker may attach one of their stored credentials (`registry_credentials`: encrypted with MultiFernet under
`EMPIREO_CREDENTIAL_KEYS`, with `EMPIREO_CREDENTIAL_KEY` still accepted, never returned by the API); it is offered
only to the host it was saved for, and never to a host typed into a form. Connect, rotation and
`POST /me/registry-credentials/{id}/check` probe pull and push without committing blobs, manifests or tags.
Deleting a credential that a brain still uses returns 409 unless `force=true`. Without a credential the read is
anonymous, within the registry's limits. Every registry client, hosted or external, is built per call by
`brains.clients.access_for`, authenticated in process and kept out of the Docker credential store. External
reads use a guarded requests session: each hop is resolved, checked and pinned, redirects are re-validated, and
a stored credential is sent to a Bearer realm only when that realm is the registry host and port, is a documented
auth host (`auth.docker.io` for Docker Hub), or is listed in `config.token_realm_hosts`. A custom registry whose
token server is on another host, such as GitLab, must list that host in `config.token_realm_hosts`. Sibling hosts
are not trusted merely because they share a public suffix. ECR reads exchange the stored IAM key for the
temporary `AWS:<token>` Basic credential; the long-lived secret is never sent to the registry.
Remote `search` and `explain` for an external brain reuse the same `RegistryProvider.authenticate()` path and
send only pull access to Vitruvio Server, as Bearer or Basic. ECR forwards the temporary registry password,
never the IAM secret. Queries stay pinned to the authorized manifest digest. Write-capable BYO brains
(`external_can_push`) can stage unsigned drafts in an Empireo-hosted draft repository. Empireo mirrors the
pinned external head first; ingest workers receive a pull-only Empireo token for that mirror and pull/push
only for the draft repository. The mirror is recorded for cleanup before it is written, including when no
draft is produced, and expiry removes every tag in that mirror once nothing still needs it. External
credentials stay in the API. Publication happens
after human approval: Empireo verifies the signed snapshot, copies it by digest, checks the tag before and after
the update, and reindexes. Read-only connections receive `403 EXTERNAL_WRITE_NOT_GRANTED`. The capability is
gated by `EMPIREO_EXTERNAL_RUNTIME_ENABLED` (default false). When it is on, the brain owner needs a `runtime` or
`complete` entitlement and the monthly query quota is reserved in Redis. The web UI reads
`GET /me/registry-credentials/options` for those operator flags, never returns a stored secret, and shows
write controls only when `external_can_push` is verified.
Vitruvio Server 0.52.0 must allow delegated public registries
(`VITRUVIO_SERVER_ALLOW_DELEGATED_PUBLIC_REGISTRIES=1`) and keep a job credential key.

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

### Installs and the deep reader

The cheap index answers the repository page; everything under Modules, Catalog, Search and a block page needs the
brain installed. An install is keyed by the manifest digest the index resolved (`brain_installs`), lives under
`EMPIREO_CACHE/<sha256(repository)[:16]>/<manifest hex>/` as a disposable `vitruvio.toml` plus the OCI layout, and
is made by the runtime's own pull with the registry client injected per call and a pull token this API minted for
itself: never `login()`, never process-global credentials. After the pull the API confirms the tag did not move
during it, runs `verify` (the integrity stamp), `auth_status` and `auth_attribution` (the authenticity stamp), and
writes a rebuildable per-snapshot projection (`projection.sqlite`) beside the layout: browse rows, the casefolded
JSON used by `contains`, reverse references, and the catalog tree as ids and counts. The projection holds digest-derived data
only; signature verdicts stay on the trusted reader. A format-version change rebuilds it. `contains` pages from
that file. `GET /catalog` returns class ids, labels, structure and direct/effective counts; source rows for one
class come from `GET /catalog/sources` (`membership=direct|effective|unclassified`, `limit`/`offset`). `offset` is capped at 100000, as on `/history`. The tree carries `unclassified_count` and not the unclassified ids. One install per digest at a time, held with a Redis lock in the arq worker rather than an
in-process lock. A `BrainService` is opened once per install and every call runs off the event loop
(`asyncio.to_thread`): `blocks`, `resolve` + `related`, `content`, `catalog_tree` / `catalog_browse` / `catalog_sources`, `search`,
`history`. The runtime's errors reach the client with their code, hint and retryability and the status the runtime
maps them to. `GET /history` takes `limit` (1–200; a larger value is 422, not a clamp; the default stays 100) and
`offset` (0–100000). The index orders by `created_at` descending and then by digest, so a page does not reshuffle
when two snapshots share a timestamp. `GET /content` displays inline only `application/pdf`, `image/png`, `image/jpeg`, `image/gif`, `image/webp`, and
`text/plain` or `text/markdown` (both sent as `text/plain; charset=utf-8`, up to 512 KiB). `text/html` and
`image/svg+xml` are attachments and are not served as those types. Raster and PDF responses carry
`Content-Security-Policy: default-src 'none'` so an image and a PDF viewer still paint. Every other response adds
`sandbox`.

## Knowledge proposals

A proposal is (target brain, target branch, offered snapshot: source repository + tag). The contributor publishes
their version to their own repository (a pull of the target, their commits, a push); the token server never lets
them push to the target. empireo plans the proposal on a workspace copy of the target's install: the runtime's
`fetch` brings the offered history and its signatures beside ours (source client injected per call), `reconcile
plan` reports the common ancestor, the changes per module, a verdict per incoming block (validated, contradicted,
pending_review, rejected) and what each strategy keeps (merge keeps their snapshots and signatures; rebase and
squash mint new identities), and `auth_status(offered=True)` judges the offered snapshot as an offer, where an
unlisted key is attributable rather than an impersonation. The workspace shares install bytes by reflink or
hardlink, and those extra bytes count toward the install cache. The page shows all of it and the exact commands; the
merge happens in the maintainer's CLI, signed or not by them, and the push that follows is indexed like any other.
When the new head's history contains the offered snapshot, the indexer marks the proposal merged. States:
open → planning → planned | blocked | failed → merged | closed.

## Vocabulary

| Protocol / vitruvio | In empireo |
|---|---|
| OCI repository + tag | brain + branch/tag (`main` ↔ `latest`, branch `x` ↔ `br.x`, anything else is a release) |
| snapshot (digest, `parents[]`, trust root) | commit; history is a hash-linked DAG |
| module (canonical, episodic, semantic, procedural, provenance) | top-level folder, each with its Merkle root |
| block | file; canonical blocks are evidence, the rest is derived knowledge |
| integrity (`verify`) and authenticity (`auth status`) | two badges, always separate |
| trust root key / signature record | "signed by @handle" when the fingerprint matches a verified SSH key |
| offered snapshot + `reconcile plan` | knowledge pull request (reviewed here, merged with the CLI) |

See `docs/der.md` for the data model and `adr/` for the decisions.

See ADR-0012 for per-request expiry checks, API availability and scoped hosted token refresh.
