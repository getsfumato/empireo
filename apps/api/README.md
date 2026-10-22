# empireo-api

FastAPI service. Three jobs: verify Clerk sessions and keep the users/projects/brains model; mint the tokens the
OCI registry trusts (`GET /v2/token`) and consume its push notifications; read brains, cheaply from the registry
(manifest, snapshot, referrers) and deeply from a cached install through `vitruvio.runtime.BrainService`.

```console
uv sync                                                        # from the repository root
uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head
uv run --project apps/api empireo-api                          # http://localhost:8000
uv run pytest apps/api                                         # against the compose Postgres
```

Configuration is `EMPIREO_*` in the environment or `apps/api/.env` (see `.env.example`); the Clerk keys are also
read under the names the web app uses. Routes of this phase: `GET /api/me`, `POST /api/me/onboarding`,
`/api/me/ssh-keys` (+ `/import-github`), `/api/me/tokens`, `POST /hooks/clerk`. Migrations: `alembic revision
--autogenerate -m "..."` after changing `empireo_api.db.models`.
