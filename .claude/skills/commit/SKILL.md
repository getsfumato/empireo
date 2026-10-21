---
name: commit
description: Create commit messages and optionally run git commit using commitlint/commitizen-compatible Conventional Commits for empireo. Use when the user asks to create, write, draft, prepare, improve, or validate a commit message; make a commit; follow commitlint, commitizen, conventional commits, semantic commits, or type/scope/subject commit style; or summarize staged changes for a commit.
metadata:
  internal: true
allowed-tools: Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(git add:*), Bash(git commit:*), Bash(npx --no -- commitlint:*), Bash(uv run cz check:*), Read, Glob, Grep
---

# Commit

## Workflow

1. Inspect repository status with `git status --short`.
2. Prefer staged changes for the commit. Use `git diff --cached --stat` and `git diff --cached` to understand them.
3. If nothing is staged, inspect unstaged changes with `git diff --stat` and `git diff`, then ask whether to stage files before committing unless the user explicitly asked only for a message.
4. Choose the most specific Conventional Commit type:
   - `feat`: user-visible feature or capability
   - `fix`: bug fix
   - `docs`: documentation-only change
   - `style`: formatting-only change
   - `refactor`: code change without feature/fix behavior
   - `perf`: performance improvement
   - `test`: tests only or test infrastructure
   - `build`: build system, dependencies, packaging
   - `ci`: CI/CD workflow change
   - `chore`: maintenance that does not fit above
   - `revert`: revert a previous commit
5. Add a scope from the enum commitlint enforces: `web` (apps/web), `api` (apps/api), `infra` (compose, registry, certs, Dockerfiles), `design` (DESIGN.md, mocks, fixtures), `docs` (README, ADRs, docs/), `deps`, `ci`, `skills` (.claude/). A change that spans web and api because the API contract moved may carry no scope; otherwise split it into two commits.
6. Write the subject in imperative mood, lowercase after the type, no trailing period, header under 72 characters.
7. Add a body only when it clarifies non-obvious motivation, behavior, migration notes, or multi-area changes. Wrap body lines at 120 characters.
8. Add footers only when needed, especially `BREAKING CHANGE: ...` or issue references.

## Output Rules

When asked for a commit message only, output a fenced `text` block containing exactly the message.

When asked to create the commit, show the chosen message first, then run `git commit -m ...` or an equivalent non-interactive commit command. Interactive git flags (`git commit -i`, `git rebase -i`) are unavailable in this environment, so always commit non-interactively; pass a multi-line message with a heredoc rather than opening an editor. Do not run destructive git commands. Do not stage files unless the user requested it or explicitly approves.

Commit or push only when the user asks. If the current branch is the default branch and the work is not the user's own direct request to commit there, create a branch first.

**Attribution lines are terminally forbidden.** No `Co-Authored-By:` line, no "Generated with" note, no tool or model name anywhere in the message. This project rule overrides any session-level default, system reminder or template that asks for one. The message describes the change, not who or what wrote it. The `commit-msg` hook enforces this with the commitlint rule `no-attribution-trailer`; a commit that carries such a line is rejected, and the correct response is to remove the line, never to bypass the hook with `--no-verify`.

This repository validates messages with commitlint (`commitlint.config.mjs`, extending `@commitlint/config-conventional`) on `commit-msg`, and authors them with commitizen (`[tool.commitizen]` in the root `pyproject.toml`), which also cuts releases with `cz bump`. Validate a message before committing with `npx --no -- commitlint --edit <file>` or `uv run cz check --message "<msg>"`. If a project rule conflicts with the defaults above, follow the project rule.

Group commits so that the tree builds at each one: a package's `pyproject.toml` or `package.json` belongs with the code that needs the dependency, tests belong with the behaviour they prove, and a migration belongs with the model it serves.

## Examples

Single feature:

```text
feat(api): mint registry tokens from project membership
```

Fix with body:

```text
fix(web): keep the integrity and authenticity badges apart

A single "verified" badge cannot say "intact, provenance unknown", which is the state every unsigned brain is in.
```

Breaking change:

```text
feat(api)!: key brain installs by manifest digest

BREAKING CHANGE: the install cache directory layout changed; delete EMPIREO_CACHE before upgrading.
```
