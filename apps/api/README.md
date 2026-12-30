# empireo-api

FastAPI service for empireo: Clerk sessions, the registry token server, and the brain reader. Deep reads wait
on a cached install; index, install, and proposal planning run in a separate worker.

## Prerequisites

- Python 3.11 and [uv](https://docs.astral.sh/uv/)
- Postgres 16 and Redis 7 (`docker compose -f infra/compose.yaml up -d`)

## Setup

From the repository root:

```console
uv sync --locked --all-packages
infra/scripts/gen-dev-keys.sh
uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head
```

Copy `apps/api/.env.example` to `apps/api/.env`. It sets `EMPIREO_ENV=development`, which may keep the
built-in registry hook secret. Any other value, or none, makes the API and the worker refuse to start unless
`EMPIREO_REGISTRY_HOOK_SECRET` is set to something else. The error names that variable and does not print the
secret.

## Run

```console
uv run --project apps/api empireo-api
uv run --project apps/api arq empireo_api.jobs.WorkerSettings
```

The API listens on `http://127.0.0.1:8000`. Interactive docs are at `/docs`. The same worker entrypoint is
`uv run --project apps/api empireo-worker`. Compose can start it with
`docker compose -f infra/compose.yaml --profile worker up worker`.

## Tests

```console
uv run pytest apps/api
```

Postgres must be up. The job tests also need Redis on `localhost:6379` and use database 15.

## History and content

`GET /b/{owner}/{project}/{brain}/history` takes `limit` (default 100, maximum 200) and `offset` (default 0,
maximum 100000). A `limit` above 200 is 422, not a shorter page. An `offset` past the head's `history_count` is an
empty list, and the reader is not called. The index orders by `created_at` descending and then by digest.

`GET /b/{owner}/{project}/{brain}/content/{digest}` requires `sha256:` and 64 hex digits. It inlines only
`application/pdf`, `image/png`, `image/jpeg`, `image/gif`, `image/webp`, and `text/plain` or `text/markdown` (sent
as `text/plain; charset=utf-8`, up to 512 KiB). `text/html` and `image/svg+xml` are attachments. The media type is
lowercased and its parameters are stripped before that decision.

Routes, the data model, and why the process is split this way are in the FastAPI docs, `docs/`, and `adr/`.

Set EMPIREO_TEST_REDIS_URL to select a disposable Redis database for job tests (default redis://localhost:6379/15).

## Optional hosted search

Leave EMPIREO_PINNED_SEARCH_URL and EMPIREO_RUNTIME_TOKEN unset for standalone use.
Only enable search with a trusted HTTPS /v1/search endpoint that enforces
brain.expected_manifest_digest before execution. The gateway requires the registry
signing key, sends a scoped pull token and checks the result digest. Disabled
deployments return 503 for search. External brains also return 503 unless
`EMPIREO_EXTERNAL_RUNTIME_ENABLED=true`; leave that off by default. When it is
on, the brain owner needs a runtime or complete entitlement. Write-capable
connections may also stage drafts and publish after human approval.
See ADR 0013 for the migration gates.
The platform uses the published PyBoltzmann 0.14.0 wheel for protocol reads.
Use the workspace lock for both the API and worker.

## Draft ingestion and runtime access

Run the Alembic migration even on standalone deployments. The runtime routes are
under the configured API prefix. They accept a Clerk session and a platform
reference with `owner`, `project`, `brain` and optional `tag`.

- POST `/runtime/v1/search` accepts the same search parameters as the brain search route.
- POST `/runtime/v1/ingestions` accepts `source_id` (UUID) and `media_type`
  (text/plain, text/markdown, application/pdf or the type of a `.docx`). It returns 202 and a platform
  job ID. Only owners and maintainers can submit drafts.
- GET `/runtime/v1/ingestions/{job_id}` checks the submitter, current write access
  and pinned tag again. It exposes job status, and whether the job can be
  started again. A moved tag returns 409.

Keep EMPIREO_PINNED_DRAFT_URL unset until the private service supports the
manifest precondition both on submission and worker execution, and can
publish unsigned drafts to another repository (Vitruvio v0.40.0). The
configured URL must be an HTTPS ingestion endpoint accepting the service
bearer. The API grants pull access to the brain and push access only to its
`-draft` repository, and never delegates signing
([ADR-0019](../../adr/0019-draft-repositories.md)).

A trusted staging process must place the input in
`s3://<EMPIREO_DRAFT_SOURCE_BUCKET>/drafts/<user UUID hex>/<source UUID hex>`.
Both UUIDs use lowercase hexadecimal without hyphens. The worker needs read
access to the staging bucket. The API accepts neither arbitrary URLs nor
runtime settings. Source upload and draft publication are separate operations.

### Recovering draft submissions

Keep `EMPIREO_DRAFT_IDEMPOTENCY_ENABLED=false` until the private endpoint
atomically deduplicates `Idempotency-Key` across workers and restarts and
returns the same job UUID on replay. It must retain keys throughout the retry
window, reject reuse with a different payload and never enqueue a second job.
Keep staged source bytes immutable. Each user, brain, source UUID and requested
tag identifies one submission. Use a new source UUID for a new ingestion.

The API commits a reservation before sending a request. If the response or the
final database write is lost, the error includes the platform job ID. A pending
job can be reconciled by repeating the original POST with identical parameters.
The same POST starts a job again when its registry tokens expired before it
ended (`CREDENTIAL_EXPIRED`). `EMPIREO_DRAFT_TOKEN_TTL_SECONDS` sets how long
they last, an hour at most.
A changed manifest or payload returns 409. Downgrading the reservation migration
requires reconciling any outstanding reservations first.
