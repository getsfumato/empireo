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

Copy `apps/api/.env.example` to `apps/api/.env`. `EMPIREO_ENV` defaults to `development`, which may keep the
built-in registry hook secret. Any other value makes the API and the worker refuse to start unless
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
signing key, sends a scoped pull token and checks the result digest. External brains
and disabled deployments return 503 for search. See ADR 0013 for the migration gates.
The workspace pins a Git revision of PyBoltzmann until audit_history ships on PyPI.
Use the workspace lock for both the API and worker.
