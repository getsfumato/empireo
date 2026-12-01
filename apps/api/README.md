# empireo-api

FastAPI service for empireo: Clerk sessions, the registry token server, and the brain reader. Deep reads wait
on a cached install; index, install, and proposal planning run in a separate worker.

## Prerequisites

- Python 3.11 and [uv](https://docs.astral.sh/uv/)
- A checkout of [vitruvio](https://github.com/getsfumato/vitruvio) at `../vitruvio` (the API depends on it as a path)
- Postgres 16 and Redis 7 (`docker compose -f infra/compose.yaml up -d`)

## Setup

From the repository root:

```console
uv sync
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

Routes, the data model, and why the process is split this way are in the FastAPI docs, `docs/`, and `adr/`.
