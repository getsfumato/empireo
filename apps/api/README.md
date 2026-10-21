# empireo-api

FastAPI service. Three jobs: verify Clerk sessions and keep the users/projects/brains model; mint the tokens the
OCI registry trusts (`GET /v2/token`) and consume its push notifications; read brains, cheaply from the registry
(manifest, snapshot, referrers) and deeply from a cached install through `vitruvio.runtime.BrainService`.

```console
uv sync                                   # from the repository root
uv run --project apps/api empireo-api     # http://localhost:8000
uv run --project apps/api pytest
```
