// Fast checks only; typecheck, tests and the API's mypy run in CI. A hook that takes thirty seconds is a hook
// people bypass with --no-verify, which loses the fast checks too.
export default {
  "apps/web/**/*.{ts,tsx,js,mjs}": (files) => [
    `npx --no -- eslint --config apps/web/eslint.config.mjs --fix --max-warnings 0 --no-warn-ignored ${files.join(" ")}`,
  ],
  "apps/api/**/*.py": (files) => [
    `uv run --project apps/api ruff check --fix ${files.join(" ")}`,
    `uv run --project apps/api ruff format ${files.join(" ")}`,
  ],
};
