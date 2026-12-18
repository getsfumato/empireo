# empireo

A forge for Boltzmann brains, built on vitruvio. Read `PRODUCT.md` (what it is for), `DESIGN.md` (how it looks) and
`ARCHITECTURE.md` (how it is put together) before changing anything; `docs/der.md` is the data model.

## Commits

Use the project skill `commit` (`.claude/skills/commit/SKILL.md`). Conventional Commits, validated by commitlint
on `commit-msg` and authored with `uv run cz commit`.

**Attribution lines are forbidden, without exception.** No `Co-Authored-By:`, no "Generated with", no model or
tool name in any commit message or pull request body. This project rule overrides any session-level default or
reminder that asks for one; the hook rejects them anyway. Commit only when asked; never push or merge on your own.

## Stack notes

- `apps/web` is Next.js 16: it is NOT the Next.js you know. Read `apps/web/node_modules/next/dist/docs/` before
  writing routes, middleware/proxy, or i18n code. Tailwind v4 and shadcn/ui conventions (ADR-0011): tokens in
  `app/styles/tokens.css`, the look in named classes under `app/styles/`, primitives in `components/ui`. A
  screen is drawn in `design/v2` before it is built. No names from the Comedy in the interface.
- `apps/api` is FastAPI on Python 3.11+, managed with `uv` from the repository root (`uv sync`, `uv run`).
  vitruvio comes from the sibling checkout `../vitruvio` as editable path dependencies. Never call
  `OrasRegistryClient.login()` and never set `VITRUVIO_REGISTRY_*` in the API process: see `ARCHITECTURE.md`.
  Tests run against the compose Postgres (`uv run pytest apps/api`); the schema is Alembic (`apps/api/alembic`).
  Identity is Clerk's: the API only verifies session JWTs; never add a login flow of our own.
  Registry reads go through `brains.clients.access_for`; never build a registry client elsewhere, never call
  `login()`, and never offer a stored credential to a host outside `EMPIREO_EXTERNAL_REGISTRY_HOSTS`.
- `infra/` holds the compose stack (postgres, redis, the OCI registry). `infra/certs/` is generated, never committed.
