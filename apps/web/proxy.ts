import { clerkMiddleware } from "@clerk/nextjs/server";
import { hasLocale } from "next-intl";
import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Clerk first (it reads the session and sets its headers), then next-intl's locale negotiation and /{locale}
// prefix. Routes are not protected here: each page that needs a session checks it itself. The API lives behind
// /api (rewritten to the FastAPI service in next.config.ts), never carries a locale and verifies the session
// token on its own, so it is excluded from the matcher.
const handleI18nRouting = createMiddleware(routing);

// Clerk is told where this locale's doors are, so a page that needs a session (requireUser) sends the visitor to our
// sign-in and Clerk brings them back to the page they asked for.
export default clerkMiddleware(
  (_auth, request) => handleI18nRouting(request),
  (request) => {
    const first = request.nextUrl.pathname.split("/")[1];
    const locale = hasLocale(routing.locales, first) ? first : routing.defaultLocale;
    return { signInUrl: `/${locale}/sign-in`, signUpUrl: `/${locale}/sign-up` };
  },
);

// Handles, projects and brains may contain dots and even end like a file (`ana.b`, `handbook.v2`, `next.js`), so no
// extension can tell a page from an asset. The matcher skips what is not a page by where it lives instead: Next
// internals, /api, /.well-known (rewritten to the API, which the CLI's login reads), files at the root (the favicon and
// app icons), files directly under public/art and public/brand, and a locale's social image. A handle named `art` still
// runs it: only a single file name under those folders is skipped.
export const config = {
  matcher: [
    "/((?!api(?:/|$)|_next|_vercel|\\.well-known/|[^/]+\\.\\w+$|(?:art|brand)/[^/]+\\.\\w+$|[^/]+/opengraph-image(?:\\.\\w+)?$).*)",
  ],
};
