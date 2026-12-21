"use client";

import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { Link, usePathname } from "@/i18n/navigation";

/** The other language, at the same address: path and query, so a tag, a search or a sign-in's way back survive the
 * switch. Before the query is known (static rendering) it links the bare path. */
export function LangSwitch() {
  return (
    <Suspense fallback={<LangLink query={{}} />}>
      <WithQuery />
    </Suspense>
  );
}

function WithQuery() {
  const params = useSearchParams();
  // every value of a repeated key, not only the last
  const query = Object.fromEntries([...new Set(params.keys())].map((key) => [key, params.getAll(key)]));
  return <LangLink query={query} />;
}

function LangLink({ query }: { query: Record<string, string[]> }) {
  const locale = useLocale();
  const pathname = usePathname();
  const t = useTranslations("Locale");
  const other = locale === "en" ? "es" : "en";
  return (
    <Link className="lang" href={{ pathname, query }} locale={other} lang={other} hrefLang={other}>
      <span className="full">{t(other)}</span>
      <span className="abbr">{other.toUpperCase()}</span>
    </Link>
  );
}
