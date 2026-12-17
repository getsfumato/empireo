# empireo

A forge for [Boltzmann brains](https://github.com/gaussia-labs/papers): sign in, create projects, publish brains
with `vitruvio dist push`, and browse each one like a repository. Modules, blocks, canonical evidence, catalog,
snapshot history, trust root and signatures with the two verdicts the protocol insists on (integrity and
authenticity, never one badge), knowledge pull requests, public and private brains, and SSH keys tied to the
people who sign.

The engine is [vitruvio](https://vitruvio.sh); empireo adds the people, the registry and the web.

## Layout

```
apps/web    Next.js 16, i18n en/es, Tailwind v4 + shadcn/ui on the tokens from DESIGN.md
apps/api    FastAPI: Clerk-verified sessions, registry token server, brain reader over vitruvio.runtime, jobs
infra       compose stack: postgres, redis, OCI registry (CNCF distribution, token auth delegated to the API)
design      mocks (phase 2) and fixtures captured from a real brain
docs        usage.md (the whole loop), der.md (data model)
adr         decision records
```

## Develop

Requirements: Node 22, `uv`, Docker, a checkout of `vitruvio` beside this repository (`../vitruvio`).

```console
npm install                      # web workspace + husky hooks
uv sync                          # api, with vitruvio from ../vitruvio
infra/scripts/gen-dev-keys.sh    # registry token key + jwks (never committed)
docker compose -f infra/compose.yaml up -d
uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head   # the schema
npm run dev                      # web on :3000
uv run --project apps/api empireo-api   # api on :8000
uv run --project apps/api arq empireo_api.jobs.WorkerSettings   # index, install, plan
uv run pytest apps/api           # needs the compose Postgres (creates empireo_test) and Redis
```

Identity is Clerk's. Sign the CLI in once (`npx -y clerk@latest auth login`), link this checkout to the Clerk
application and pull its development keys into `apps/web/.env.local`; copy the same keys into `apps/api/.env`
(see the two `.env.example` files). The API derives the issuer and the JWKS from the publishable key.

```console
npx -y clerk@latest link --app <application_id>
npx -y clerk@latest env pull
```

Linking brains from Docker Hub or GHCR with a saved token needs `EMPIREO_CREDENTIAL_KEY` in `apps/api/.env` (a
Fernet key; see `apps/api/.env.example`). `EMPIREO_ENV` defaults to `development`. Set it to anything else only
together with an `EMPIREO_REGISTRY_HOOK_SECRET` that is not the development default; otherwise the API and
the worker refuse to start.

Commits follow Conventional Commits and carry no attribution lines; see `adr/0001-commit-policy.md`.

## Use it

The full walk-through, with every command the pages print, is [docs/usage.md](docs/usage.md). In short:

1. **Arrive.** Sign in, choose a handle, register the SSH key you sign with, mint a token with `registry:write`.
2. **Publish.** Create a project, register a brain, then from the CLI:

   ```console
   vitruvio registry login localhost:5050 --username <handle> --token-stdin < token.txt
   vitruvio auth sign <key-fingerprint>
   vitruvio dist push localhost:5050/<handle>/<project>-<brain> --tag latest --insecure
   ```

   The registry notifies empireo and the repository page fills in.
3. **Read.** Two verdicts, never one: integrity (the bytes are the snapshot) and authenticity (who stands behind
   it, judged against the trust root). When authenticity is not `authorized`, the page says why and, to a
   maintainer, what to do.
4. **Share or restrict.** Public or private per brain; members by handle per project.
5. **Link** a brain that already lives in Docker Hub or GHCR instead of pushing it.
6. **Propose.** Publish your version in your own namespace and offer it to someone else's brain. The page plans the
   reconciliation and judges every incoming block; the maintainer merges from the CLI and the proposal closes
   itself.

Why it is built this way is in [ARCHITECTURE.md](ARCHITECTURE.md) and the decision records in [adr/](adr/).

## License

MIT.

## Local application stack

From this checkout, with the sibling vitruvio checkout present and development
registry keys generated as above, run

```sh
docker compose -f infra/compose.yaml -f infra/compose.app.yaml up --build -d
```

The overlay runs migrations and starts the API and Next development server.
Use http://localhost:3000, http://localhost:8000/health/live and localhost:5050.
The API shares the registry network namespace so local OCI names resolve
identically for the browser, CLI and API. The jobs service runs the same image for indexing, installs and proposal planning.

For CLI login set EMPIREO_CLI_CLIENT_ID in apps/api/.env to the public Clerk
device client. Enable Device authorization grant, JWT access tokens and the
openid and profile scopes. Keep the client public and omit the client secret. Set EMPIREO_PUBLIC_API_URL
to the browser origin plus /api (default http://localhost:3000/api). The discovery
route returns 503 until configured. A configured audience must name the public API.
For a dedicated Clerk development client that issues JWTs without an audience,
set EMPIREO_CLI_ALLOW_MISSING_AUDIENCE=true in apps/api/.env and recreate the
API container. This defaults to false. A present audience must still match,
and the API requires the configured client ID and profile scope.
Run `vitruvio empireo login --host localhost:3000` after choosing a handle.

Private media defaults to a local volume. For S3-compatible storage set
EMPIREO_MEDIA_BACKEND=s3, EMPIREO_MEDIA_ENDPOINT, EMPIREO_MEDIA_BUCKET,
EMPIREO_MEDIA_REGION, EMPIREO_MEDIA_ACCESS_KEY and EMPIREO_MEDIA_SECRET_KEY.
Use a private, pre-created bucket with scoped access. For local S3 tests add
`--profile s3` before `up` and use http://minio:9000 inside Compose.
The optional MinIO service is for development only. Never expose it publicly.

To exercise an unreleased SDK, append `-f infra/compose.sdk.yaml` before
`up`. The API mounts the sibling pyboltzmann source read-only. Override
`PYBOLTZMANN_SRC` with an absolute path to its src directory if needed.
Omit the overlay and recreate the API to restore the locked release.

### Resume the MVP on another machine

For the unreleased integration, start in an empty working directory with GitHub CLI
authenticated. After merging a PR, clone its default branch instead of checking it out.

```sh
gh repo clone gaussia-labs/pyboltzmann gaussia/pyboltzmann
gh repo clone getsfumato/vitruvio sfumato/vitruvio
gh repo clone getsfumato/empireo sfumato/empireo
(cd gaussia/pyboltzmann && gh pr checkout 71)
(cd sfumato/vitruvio && gh pr checkout 139 && uv sync --all-packages)
cd sfumato/empireo
git switch feat/mvp-foundations
infra/scripts/gen-dev-keys.sh
```

Configure the development environment files as described above before starting.
Use the public Clerk device client ID. Keep private keys and credentials outside Git.
The SDK overlay below assumes this directory layout.

```sh
docker compose -f infra/compose.yaml -f infra/compose.app.yaml -f infra/compose.sdk.yaml up --build -d
curl -f http://localhost:8000/health/live
# Sign in at http://localhost:3000 and choose a handle before continuing.
../vitruvio/.venv/bin/vitruvio empireo login --host localhost:3000
../vitruvio/.venv/bin/vitruvio empireo whoami --host localhost:3000
```

Each machine has its own Postgres database, registry and private media volumes.
A new checkout starts empty. Recreate projects and publish from a trusted local
brain copy, or restore a consistent backup of the original volumes and keys.
Sign in again rather than transferring a CLI credential.

Release pyboltzmann first, then refresh the Vitruvio SDK pin and lockfile before
releasing Vitruvio. Finally update the API SDK pin, lockfile and CI wheel version
and checksum in Empireo. Recheck the private push, installation and media search
without the SDK overlay. Vitruvio 0.32.1 returns ordinary search hits without
media enrichment. The API signals that case with `media_unavailable`.

### Run the published packages

Use the following stack for a release smoke test, without any sibling source checkouts.
The API and jobs images verify the same Vitruvio release digest as CI.
Update `infra/runtime.env` together with the API SDK pin when a compatible bundle is published.

```sh
docker compose -f infra/compose.yaml -f infra/compose.app.yaml -f infra/compose.released.yaml up --build -d
```

Keep this overlay separate from the local SDK overlay. Supply the development keys
and environment files described above. The lockfile tracks the editable workspace.
The release build resolves the published wheel metadata with local sources disabled.
