import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Locale negotiation and the /{locale} prefix. The API lives behind /api (rewritten to the FastAPI service in
// next.config.ts) and never carries a locale.
export default createMiddleware(routing);

export const config = {
  matcher: ["/((?!api|_next|_vercel|.*\\..*).*)"],
};
