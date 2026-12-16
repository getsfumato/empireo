# empireo web

Next.js 16 (App Router), React 19, TypeScript, Tailwind v4 and shadcn/ui conventions on the tokens from `../../DESIGN.md` (ADR-0011), `next-intl` for
`en`/`es` under `/{locale}`. `/api/*` is rewritten to the FastAPI service (`EMPIREO_API_ORIGIN`, default
`http://localhost:8000`).

Read `AGENTS.md` first: this is not the Next.js you know, and the bundled docs live in
`node_modules/next/dist/docs/` (hoisted to the repository root in this workspace).

```console
npm run dev -w apps/web
npm run lint -w apps/web && npm run typecheck -w apps/web
```
