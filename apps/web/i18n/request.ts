import { hasLocale } from "next-intl";
import { getRequestConfig } from "next-intl/server";

import { routing } from "./routing";

export default getRequestConfig(async ({ requestLocale }) => {
  const requested = await requestLocale;
  const locale = hasLocale(routing.locales, requested) ? requested : routing.defaultLocale;
  return {
    locale,
    // one "now" per request, shared with client components, so "2 days ago" reads the same on the server and after
    // hydration; without it next-intl falls back to each side's own clock and reports ENVIRONMENT_FALLBACK
    now: new Date(),
    messages: (await import(`../messages/${locale}.json`)).default,
  };
});
