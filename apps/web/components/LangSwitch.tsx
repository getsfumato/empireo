"use client";

import { useLocale, useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/navigation";

export function LangSwitch() {
  const locale = useLocale();
  const pathname = usePathname();
  const t = useTranslations("Locale");
  const other = locale === "en" ? "es" : "en";
  return (
    <Link className="lang" href={pathname} locale={other} lang={other} hrefLang={other}>
      <span className="full">{t(other)}</span>
      <span className="abbr">{other.toUpperCase()}</span>
    </Link>
  );
}
