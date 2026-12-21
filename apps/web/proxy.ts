import { clerkMiddleware } from "@clerk/nextjs/server";
import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Clerk first (it reads the session and sets its headers), then next-intl's locale negotiation and /{locale}
// prefix. Routes are not protected here: each page that needs a session checks it itself. The API lives behind
// /api (rewritten to the FastAPI service in next.config.ts), never carries a locale and verifies the session
// token on its own, so it is excluded from the matcher.
const handleI18nRouting = createMiddleware(routing);

export default clerkMiddleware((_auth, request) => handleI18nRouting(request));

// Handles, projects and brains may contain dots (`ana.b`, `handbook.v2`, even `next.js`), so the matcher cannot skip
// every path with a dot in it: it skips Next internals, /api, /.well-known (rewritten to the API, which the CLI's login
// reads) and paths whose last segment ends in a static-asset extension.
export const config = {
  matcher: [
    "/((?!api(?:/|$)|_next|_vercel|\\.well-known/|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|webmanifest|txt|xml)$).*)",
  ],
};
