import type { Metadata } from "next";
import { setRequestLocale } from "next-intl/server";

import { LegalPage, legalMetadata } from "@/components/LegalPage";
import type { Locale } from "@/i18n/routing";

export async function generateMetadata({ params }: PageProps<"/[locale]/refunds">): Promise<Metadata> {
  return legalMetadata((await params).locale as Locale, "refunds");
}

export default async function Page({ params }: PageProps<"/[locale]/refunds">) {
  const locale = (await params).locale as Locale;
  setRequestLocale(locale);
  return <LegalPage locale={locale} doc="refunds" />;
}
