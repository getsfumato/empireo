# Private query gateway

The tested server is Vitruvio v0.57.0. Drafts need v0.40.0 or later. Configure the HTTPS search
endpoint and service token together. Every search sends the authorized
manifest digest and a short-lived repository pull credential. An incompatible
server fails closed. Never retry without the digest.

The API exposes only a code under `detail` and, for recognized runtime
errors below, a boolean `retryable`. It discards upstream messages and hints.

| HTTP | Public codes |
| --- | --- |
| 400 | CONFIG_INVALID, USAGE, QUERY_FAILED, MEMORY_TYPE_INVALID, ACTOR_ID_INVALID, CATALOG_INVALID, BRANCH_NAME_INVALID |
| 403 | DESTINATION_REFUSED, POLICY_REFUSED |
| 404 | not_found (NOT_FOUND, REFERENCE_NOT_FOUND, BLOCK_NOT_FOUND, BRANCH_NOT_FOUND, BRAIN_NOT_FOUND, code only) |
| 409 | MANIFEST_CHANGED (code only, refresh authorization and head before retrying) |
| 409 | BUSY, SESSION_BUSY, BRAIN_STALE, OCI_TAG_MOVED, PUSH_RACED, DIVERGED, COMMIT_FAILED, RECONCILE_OPEN, RECONCILE_BLOCKED, RECONCILE_FAILED, RESOLUTION_REFUSED, ROLLBACK_REFUSED, BRANCH_EXISTS, BRANCH_UNMERGED, BRANCH_REFUSED |
| 410 | BLOCK_TOMBSTONED |
| 422 | USAGE, VALIDATION_REJECTED, AUTHENTICITY_FAILED, NO_COMMON_ANCESTOR |
| 502 | REGISTRY_FAILED, EXTERNAL_AUTH_FAILED, EXTERNAL_RATE_LIMITED |
| 503 | INSTALL_INTERRUPTED, RUNTIME_UNAVAILABLE (other well-formed 503 errors) |

Invalid search digests and missing or non-list `evidence.matches` return 502 RUNTIME_ERROR. An empty list is valid.

Other status/code pairs, malformed errors, redirects and transport failures
return 502 RUNTIME_ERROR. Timeouts return 504 RUNTIME_TIMEOUT. These
responses carry only a code.

A deployment without the endpoint returns 503 RUNTIME_UNAVAILABLE with only a
code: the web reads the missing `retryable` as "not offered here". An endpoint
that is set but cannot be used (not HTTPS, no service token, no signing key)
returns it with `retryable: false`, a fault. External brains return the same
503 unless `EMPIREO_EXTERNAL_RUNTIME_ENABLED=true`. That flag stays off by
default.

## Hosted reads

Set `EMPIREO_PINNED_SEARCH_URL` and `EMPIREO_PINNED_EXPLAIN_URL` to the
private HTTPS endpoints ending in `/v1/search` and `/v1/explain`. Set
`EMPIREO_RUNTIME_TOKEN` to the service bearer through secret storage.
For a private CA, mount its PEM bundle and set `EMPIREO_RUNTIME_CA_FILE`.
Leave both URLs empty to disable hosted reads. Drafts have their own
settings, below.

## External reads

Keep `EMPIREO_EXTERNAL_RUNTIME_ENABLED` unset or false until an operator is
ready to offer BYO queries. Before enabling it, set
`EMPIREO_DRAFT_RETENTION_ENABLED=true` on the API and worker so draft and
mirror expiry actually run. When the runtime flag is true, `/search`, `/explain`,
`/runtime/v1/search`, `/runtime/v1/explain` and MCP `search`/`explain` may
query a linked external brain the caller is already allowed to read, if the
brain owner holds a `runtime` or `complete` entitlement. Other owners receive
`402 runtime_plan_required`. The brain owner pays: a caller who can read a
public or shared brain spends that owner's query allowance. Redis reserves
one query before the gateway runs. A client `Idempotency-Key` does not skip
the reservation.
Empireo authorizes the caller first, then asks the registry adapter for a
pull-only credential. Bearer registries receive a short-lived repository
token. Basic-only registries receive Basic. Amazon ECR receives only the
temporary `AWS:` password from `GetAuthorizationToken`. The long-lived IAM
secret never leaves Empireo. Credentials are not logged or returned.

The query server must be Vitruvio 0.52.0 or later. Keep one version for
query, ingest and worker. Allow the hosted registry in
`VITRUVIO_SERVER_ALLOWED_REGISTRIES`. Set
`VITRUVIO_SERVER_ALLOW_DELEGATED_PUBLIC_REGISTRIES=1` so a request that
brings its own credential may name a public HTTPS registry. Set
`VITRUVIO_SERVER_JOB_CREDENTIAL_KEY` on ingest and worker. Do not set
`VITRUVIO_REGISTRY_*` on the API. Write-capable BYO brains may ingest drafts
when the same flag is on; read-only connections receive `403 EXTERNAL_WRITE_NOT_GRANTED`.

A refused credential returns 502 `EXTERNAL_AUTH_FAILED`. A registry that is
down or times out returns 502 `REGISTRY_FAILED`. A 429 from any adapter
returns 502 `EXTERNAL_RATE_LIMITED`. A digest mismatch returns 409
`MANIFEST_CHANGED`. Unauthorized readers still see 404.

A public registry that answers `/v2/` with 200 and has no stored credential
cannot mint a token. Vitruvio Server 0.57.0 still requires a non-empty
`X-Registry-Authorization` value and always forwards it, and it has no
anonymous-delegation scheme. Empireo therefore sends `Bearer anonymous` in
that case. A registry that rejects unknown bearer tokens needs a Vitruvio
change that can delegate an anonymous pull.

Clients with a Clerk session POST to `/api/runtime/v1/search` or
`/api/runtime/v1/explain` using the same JSON request.

```json
{"owner":"alice","project":"project","brain":"book","tag":"latest","text":"platform","limit":10}
```

The reader routes under `/api/b/{owner}/{project}/{brain}` take the same
operations and accept a Clerk session or an API-enabled CLI token with the target in the path and optional
`?tag=`. See the generated OpenAPI SearchResult and ExplainResult schemas.
Both responses identify the authorized manifest. Search returns ranked
matches and declared and effective embedding tags. Explain returns the
planner's chosen plan, alternatives and diagnostics without executing it.

Only the query service selects embedding profiles. Configure
`VITRUVIO_SERVER_EMBEDDING_PROFILES` for exact model tags and allowlist
the registry and embedding hosts. An empty embedding config requests
selection from the verified snapshot. Callers cannot override it. A profile
without a `base_url` needs no entry in `VITRUVIO_SERVER_ALLOWED_EMBEDDING_MODELS`.
`EMBEDDING_MISMATCH` indicates different declared and effective models.
`SEMANTIC_RANKING_UNAVAILABLE` indicates a nonsemantic result.
`PLAN_DEGRADED` indicates planner degradations. Avoid assuming that a
successful search used a semantic encoder.

Successful, reauthorized reads record one `query.search` or `query.explain`
event for the project owner. BYO queries on a runtime or complete plan are
billable. Hosted queries stay nonbillable unless the owner's plan includes a
query allowance. A failed or cancelled query records nothing and releases
its reservation. Each execution that reaches the runtime consumes quota.
No query text, credentials or results are stored in these events. No billing
provider is contacted. If Redis is down, a metered query returns
`503 QUOTA_UNAVAILABLE`. Committed billable events in Postgres stay
authoritative if Redis fails after the ledger write. Pages and embedding
tokens are not counted on these query paths and are not enforced yet.

Operational counters for connection checks, queries, polling, webhooks and
promotion use provider-level labels only (`hosted`, `oci`, `harbor`,
`dockerhub`, `ghcr`, `ecr`). They never record hosts, repositories or
credentials. A metrics failure cannot fail the request. There is no public
metrics endpoint; the process writes `empireo.metrics` log lines.

## Drafts

Off unless `EMPIREO_PINNED_DRAFT_URL`, `EMPIREO_DRAFT_SOURCE_BUCKET` and `EMPIREO_DRAFT_IDEMPOTENCY_ENABLED` are all
set. [ADR-0019](../adr/0019-draft-repositories.md) says why it is done this way. A submission sends:

| What | Value |
| --- | --- |
| `Idempotency-Key` | The platform job ID, the same every time it is submitted |
| `X-Registry-Authorization` | `pull` on the brain |
| `X-Registry-Output-Authorization` | `pull` and `push` on the draft repository, nothing else |
| `output.repository` | The brain's repository with `-draft` after it |
| `publish` | `draft`: a governed brain is published unsigned |

The worker publishes `ingest-<upstream job id>` there. The runtime and its workers must be allowed to reach the
registry and to read `s3://<bucket>/drafts/`.

A write-capable BYO brain uses the same draft contract. Empireo first mirrors the pinned external head
into `<handle>/<project>-<brain>` on the Empireo registry. Ingest workers read that temporary Empireo
mirror, not the user's registry. The source credential is a pull-only Empireo token for the mirror.
The output credential is pull and push on `<handle>/<project>-<brain>-draft`.
External credentials stay in the API and are never sent to an ingest worker.
Unsigned drafts and the Empireo mirror expire after seven days when
`EMPIREO_DRAFT_RETENTION_ENABLED=true`. That flag defaults to false.
Publication copies the signed snapshot by digest, checks the tag, updates it, checks again, and marks the
request approved only after indexing confirms the signed head. If the tag moved before publication the request
becomes `stale`. If another writer wins the tag after the update, the request becomes `failed` with
`EXTERNAL_PROMOTION_RACED` and the signed manifest remains available by digest. ECR immutable tags return
`EXTERNAL_TAG_IMMUTABLE`. OCI tags have no atomic compare-and-swap, so a
dedicated Empireo-only push account and a managed tag are recommended.
Expired drafts are deleted only from the Empireo draft repository.

A job whose tokens expired answers `status: failed` with `error.code` CREDENTIAL_EXPIRED and `retryable: true`. Repeat
the same POST to start it again. Any other failure needs a new source ID.

CI builds the server image from the pinned release commit. It uses disposable
loopback HTTP registries for an anonymous smoke check and an authenticated
private test. The private test uses signed synthetic identities, a real
Distribution token verifier and PostgreSQL. It compares the ordered results
with local Vitruvio and exercises authorization, rotation and tag changes.

Completed jobs with changes include a `draft_digest` in the gateway response. The gateway checks the reserved
repository, job-specific tag and SHA-256 digest format. Partial and unchanged results omit this field. The digest
identifies the expected manifest. Reviewers must verify it against the registry before signing.

## Scanned pages

This needs Vitruvio Server 0.56.0 or later on ingest and worker. Use 0.57.0 or later when the worker holds a provider key:
an earlier one lets a job spend it on any embedding model of that provider.

The runtime extracts the text of PDF and Word files. PDF pages whose text it cannot read reliably, or that may have more in
a picture or a drawing, are listed as unread unless a model reads them, and so are the pictures inside a Word file. These
include scanned pages and some typed ones, and a PDF page is sent whole, with all its text. That takes two decisions:

1. The operator sets `EMPIREO_OCR_PROVIDER` and `EMPIREO_OCR_MODEL`, and `EMPIREO_OCR_BASE_URL` for a provider without an
   address of its own. `EMPIREO_OCR_MAX_PAGES` limits each job (100 by default). The API never holds the key: it belongs
   to the Vitruvio worker. List the model first in `VITRUVIO_SERVER_ALLOWED_OCR_MODELS`, and the address in
   `VITRUVIO_SERVER_ALLOWED_OCR_URLS`, or the runtime refuses the jobs.
2. The brain's owner turns it on in the brain's settings, which name who receives the pages. The brain keeps that name.
   When the operator moves to another provider or host, no page is sent until the owner agrees to that one. A yes to the
   earlier recipient lasts if the operator goes back to it, unless the owner saved the settings with the switch off.

The configuration is stored with the job and repeated on every retry, because the runtime refuses a different body under
the same `Idempotency-Key`. A change of either decision therefore applies to later submissions, not to a job already
reserved. Text documents never carry it.

The status of a finished job has `pages` with `total`, `unread` and `read` when its document has any.

## Managed document staging

Apply the draft_sources migration first. Configure a dedicated private bucket with a two-day lifecycle on
`drafts/` (also removes orphaned uploads). Allow the platform to create objects only with conditional PUT and
checksum validation. Give the worker read-only access. Set `EMPIREO_DRAFT_SOURCE_BUCKET`,
`EMPIREO_DRAFT_UPLOAD_ENDPOINT` (HTTPS), `EMPIREO_DRAFT_UPLOAD_ACCESS_KEY` and `EMPIREO_DRAFT_UPLOAD_SECRET_KEY`.
Use the media region. Keep managed and externally staged deployments on separate buckets. When rolling back,
disable ingestion before removing the endpoint. An unset endpoint preserves the external staging contract.

POST the raw bytes of a document to `/api/runtime/v1/sources?owner=alice&project=project&brain=book` with its
Content-Type and X-Content-SHA256 set to `sha256:` followed by lowercase hex:

| Content-Type | Limit |
|---|---|
| `text/plain`, `text/markdown` (UTF-8) | 1 MiB |
| `application/pdf` | 25 MiB |
| `application/vnd.openxmlformats-officedocument.wordprocessingml.document` (`.docx`) | 25 MiB |

Bytes that are not of the declared type return 422 `invalid_document`, and any other type 415
`unsupported_document`. Let 25 MiB through at the proxy; the API applies the limit of each type. A 201 response includes source_id, media_type, digest and expires_at. Submit the same
source_id and media_type to /ingestions within 24 hours. Retain the job ID for status after source expiration.
Use the same source ID for submission retries. Uploading again creates a distinct document. Usage events
draft.bytes and draft.jobs are internal measurements.

A managed submission reserved before expiration keeps its original idempotency key and may recover a lost
acknowledgement until one hour after the source expires, including after metadata cleanup. A timed-out POST may
have failed before reaching the worker. Retrying completes the original reservation in that case. An unlinked
job past this deadline reports 410 submission_expired. Linked jobs still support status reads.

Staging accepts HTTPS, plus HTTP on a numeric loopback address with an explicit port for tests.
EMPIREO_DRAFT_STAGING_BYTES limits each owner's aggregate uploads over 48 hours (64 MiB by default, which is two PDF
files of the largest size). Raise it where people upload many scans.
Each attempt reserves capacity before the storage request, including ambiguous failures. This limit applies
even with billing disabled. The draft.reserved events do not represent successful uploads or billable usage.

## Local device review

The CLI presents its existing device PAT to list, inspect or reject its own requests. Only a live CLI token with
both api:write and registry:write may POST to `/api/signing-requests/{code}/review-access`. The no-store response
contains two short-lived, repository-scoped pull tokens (base_token and draft_token), never a push capability.
Distribution scopes cover a whole repository, including other tags. Only current writers of that brain can obtain
these credentials. Check both downloaded manifests against base_digest and draft_digest and verify the proposed
snapshot independently. Never print or persist the tokens. A review is not approval.

## Verified SSH publication

Leave promotion disabled unless Empireo is the exclusive writer. Distribution grants push
per repository and cannot atomically compare and swap a tag. Configure
`EMPIREO_PROTECTED_REPOSITORIES` as a JSON list of complete hosted references
(including the registry host) on every API and worker. Remove external push paths,
drain uploads and wait for every previously issued push credential to expire. Verify
that even the owner can now only pull. Only then enable both
`EMPIREO_PROMOTION_ENABLED` and `EMPIREO_ALLOW_SSH_APPROVAL`. Disable promotion
and reconcile outstanding claims before removing protection.

A human explicitly selects `confirmation: "ssh"` when opening a request. The default
passkey flow stays closed. Use a signed-in Vitruvio CLI to review and approve with a
verified key. A five-minute challenge is consumed when Empireo accepts the signature.
The worker reconciles publishing requests every two minutes. If a claim remains
unresolved, check the tag, signature referrer, access, key validity and storage limit.
Do not reset a claim manually while a registry write could still be in flight.

A non-null `dispatched_at` reserves the repository across process restarts and
network timeouts. Workers only reconcile the exact signed result. If it never
appears, stop publishers, fence and drain all outstanding registry writes, then
verify the tag against the recorded base before administratively failing the
claim. Expiry or a single read of the base is insufficient evidence.

The separate `publication_fences` row survives deletion of a request or account.
For orphaned writes the worker only releases it once the expected digest is visible.
Apply the same registry fencing procedure before manually removing a stranded row.

### Passkey confirmation

Set `EMPIREO_PASSKEY_ORIGIN` to the exact public HTTPS origin of the signed-in web app
(without a trailing slash). Leave it empty to disable ceremonies. The hostname is the
WebAuthn RP ID. Use a dedicated origin, preserve Origin through the reverse proxy and
allow browser requests to the local CLI on 127.0.0.1. Publication still requires the
protected repository and promotion settings above.

With Vitruvio 0.50.0, log in locally and run `vitruvio auth passkey enroll`.
Open only a URL from your own terminal on the same machine. Verify the account,
fingerprint and operation before continuing. Registration requires a second assertion.
The browser and authenticator must support WebAuthn PRF and user verification.
Use `vitruvio auth passkey add-passkey FINGERPRINT` while the first credential
still works. Back up the encrypted local files. A synced passkey alone cannot
restore the signing key. Use `vitruvio auth passkey resume TICKET` after a lost receipt.

For `vitruvio empireo approve CODE --key FINGERPRINT`, compare the terminal and browser
repository, tag, digests and requested scopes. The scope preview comes from the CLI.
Publication independently verifies the draft. Challenges expire within three minutes.
The browser sends only WebAuthn responses to Empireo and encrypts the PRF output for
the local CLI. This requires trusting the served web application and local device.
The trust page shows confirmation separately from portable signature validity.
Automated tests simulate an authenticator. Check enrollment, cancellation, recovery,
loopback permissions and approval with a real device before enabling production.

Each registration uses its own WebAuthn user handle. Removing a passkey-bound SSH key
requires typing its fingerprint. This permanently deletes all associated registrations.
Account deletion also removes them. Re-adding a public key cannot restore these
registrations or unlock encrypted local copies.

Each signing key supports up to 32 credentials per origin. A verified enrollment
receipt must reach Empireo within 24 hours of verification. If the binding was
committed, resume works after ticket cleanup while the registration remains.
If it never arrived and the window expired, repeat enrollment for a new key or
use an existing credential to repeat add-passkey. This retry window never extends
a signing or publication challenge.

For local signing, the initial confirmation must reach Empireo before the
three-minute ticket expires. If it did not arrive, sign again with a fresh
ceremony. If the confirmation committed, the same account can resume with the
original ticket, record and signed proof even after ticket cleanup.

### Paired signing notifications

The optional subscription belongs to a single CLI login. Set `EMPIREO_PUBLIC_API_URL`
to the public web origin followed by `/api`. A CLI with API and registry write scopes
posts to `/api/cli/signer/pair`. Enter the displayed code at `/cli/signer` in a browser
signed into the same account. Codes expire in five minutes and a new code replaces
the previous one. Only the hash is stored. Never send the code to another person.

The CLI checks `GET /api/cli/signer/status` for the pairing ID, then makes outbound
requests to `GET /api/cli/signer/poll?pairing=ID`. The ID only identifies a subscription
generation. The original CLI login is required on every call. Wait up to eight seconds,
page immediately using the last code as `after` while `more` is true, then wait at
least five seconds before starting a new scan from the beginning. Suppress codes
already displayed while they remain pending. A restart may redisplay pending codes. Notifications carry no signing payload or pull credentials.
A human must still review each draft in an interactive terminal and approve it with
the configured key. Pairing grants no additional publication authority.

`DELETE /api/cli/signer/pair` cancels a pending code or subscription. It leaves the
ordinary interactive CLI login active. For a lost device, revoke its CLI token in
account settings. Revoking the token stops subsequent polls and ordinary CLI access.

### Managed draft retention and measurement

Set `EMPIREO_DRAFT_RETENTION_ENABLED=true` on API and worker instances to
schedule new managed jobs for cleanup seven days after the upstream job is linked.
Existing jobs are not backfilled. The hosted registry must support deleting a
tag by name. A worker checks up to 50 due entries every five minutes. It skips
active requests and publication fences and retries failures after an hour.
Only the job-specific ingest tag is removed from the reserved draft repository.
A BYO review mirror is recorded before it is written, whether or not a draft
follows. When nothing still needs that mirror and its window has passed, every
tag in the mirror repository is removed, including referrer fallback tags. A
cleanup that is deferred stays scheduled and is retried.
Shared manifests and blobs remain subject to normal registry garbage collection.
A signing request expires 24 hours after creation. Its audit history survives
tag expiration. The job endpoint returns 410 after the retention deadline.
Disabling the worker flag pauses collection without resetting recorded deadlines.

Quota reservations, staged bytes, accepted jobs and approved promotions are
internal events. A retry of the same upstream job or promotion does not create
another event. The billing exporter only sends the configured storage overage.

Vitruvio Server 0.57.0 requires a dedicated Fernet key in
`VITRUVIO_SERVER_JOB_CREDENTIAL_KEY` on both ingest and worker. Generate it
once per deployment with `Fernet.generate_key()`, store it in the secret
manager and keep it independent of the gateway token. Retain the previous key
during rotation until queued work drains.

A timed-out submission may have reached the server. Retry with the same account,
source, target and idempotency key before the recovery window closes. The
upstream recording must be linked before the tag can be scheduled. Without a
successful retry an unlinked tag may remain. Audit unresolved submissions
against the registry before manual maintenance. Never remove a tag by age
alone or delete a digest that another tag could share.
