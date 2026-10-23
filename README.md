# empireo

A forge for [Boltzmann brains](https://github.com/gaussia-labs/papers): sign in, create projects, publish brains
with `vitruvio dist push`, and browse each one like a repository. Modules, blocks, canonical evidence, catalog,
snapshot history, trust root and signatures with the two verdicts the protocol insists on (integrity and
authenticity, never one badge), knowledge pull requests, public and private brains, and SSH keys tied to the
people who sign.

The engine is [vitruvio](https://vitruvio.sh); empireo adds the people, the registry and the web.

## Layout

```
apps/web    Next.js 16, i18n en/es, plain CSS tokens from DESIGN.md
apps/api    FastAPI: Clerk-verified sessions, registry token server, brain reader over vitruvio.runtime, jobs
infra       compose stack: postgres, redis, OCI registry (CNCF distribution, token auth delegated to the API)
design      mocks (phase 2) and fixtures captured from a real brain
docs        der.md (data model), usage flow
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
uv run pytest apps/api           # needs the compose Postgres (creates empireo_test)
```

Identity is Clerk's. Sign the CLI in once (`npx -y clerk@latest auth login`), link this checkout to the Clerk
application and pull its development keys into `apps/web/.env.local`; copy the same keys into `apps/api/.env`
(see the two `.env.example` files). The API derives the issuer and the JWKS from the publishable key.

```console
npx -y clerk@latest link --app <application_id>
npx -y clerk@latest env pull
```

Commits follow Conventional Commits and carry no attribution lines; see `adr/0001-commit-policy.md`.

## Publish a brain

1. Sign in, choose a handle, register the SSH key you sign with (so trust roots and signatures show your handle)
   and mint an access token with `registry:write`.
2. Create a project and register a brain in it. The repository is `<registry>/<handle>/<project>-<brain>`.
3. From the CLI, once: `vitruvio registry login localhost:5050 --username <handle> --token-stdin` with a
   `vitruvio.toml` whose `[registry]` sets `insecure = true` for the plain-HTTP development registry.
4. `vitruvio dist push localhost:5050/<handle>/<project>-<brain> --tag latest --insecure`. The registry notifies the
   API and the page fills in: head, modules, history, trust root, signatures.

## Link a brain that lives elsewhere

A brain already published in Docker Hub or GHCR can be linked into a project from the project page: empireo reads
it there (anonymously, or with a read token saved under Settings · Registries) and your pushes keep going there.
Those registries do not notify empireo: re-read from the brain's Settings after a push. The API needs
`EMPIREO_CREDENTIAL_KEY` (a Fernet key, see `apps/api/.env.example`) to store credentials.

## Propose knowledge to someone else's brain

Pull their public brain into a project of your own, commit your knowledge, push to your own repository, then open
a proposal on their brain naming your repository and tag. The page shows what your snapshot would bring and how
each block was judged; the maintainer merges from the CLI and pushes, and the proposal closes itself.

## License

MIT.
