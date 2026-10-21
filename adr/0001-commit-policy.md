# ADR-0001: Conventional Commits by machine, and no attribution lines

**Decision status:** Accepted, 2026-10-21.

## Context

empireo is a monorepo with a Node front-end and a Python API. Both ecosystems have their own commit tooling, and
the sibling project vitruvio already derives its releases and changelog from Conventional Commits with
commitizen. A history that two tools read has to be written one way.

Separately, agent sessions arrive with a default that appends attribution trailers (`Co-Authored-By:`, "Generated
with ...") to commits. The maintainer has refused that in every project, repeatedly: the history describes
changes, not who or what typed them.

## Decision

- **Conventional Commits**, types from `@commitlint/config-conventional`, scopes fixed to `web`, `api`, `infra`,
  `design`, `docs`, `deps`, `ci`, `skills`.
- **commitlint** validates every message on the `commit-msg` hook (husky). **commitizen** authors messages
  (`uv run cz commit`), checks them (`cz check`) and cuts releases (`cz bump`, `CHANGELOG.md`). One hook manager,
  husky; `pre-commit` runs lint-staged (eslint for the web, ruff for the API).
- **Attribution lines are forbidden** and enforced in three layers: the commitlint rule `no-attribution-trailer`
  (rejects `Co-Authored-By:`, `Generated with`, tool URLs and signatures), the project skill `commit`, and
  `CLAUDE.md`. Bypassing the hook with `--no-verify` is itself a violation.

## Consequences

- A commit that carries an attribution line never enters the history; the error names the offending line.
- Scopes are an enum, so a new top-level area needs a change to `commitlint.config.mjs` and to the skill.
- `cz bump` versions the workspace root `pyproject.toml`; the apps carry no version of their own yet.

## What was rejected

- **pre-commit framework for the hooks.** It is what vitruvio uses, but running commitlint (a Node tool) through
  it means a second runtime inside the hook; husky is already there for lint-staged.
- **Instructions only, no hook.** A rule nobody enforces is a default waiting to reassert itself.
