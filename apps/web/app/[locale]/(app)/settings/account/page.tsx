import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { CloseAccount } from "@/components/CloseAccount";
import { Sessions, SignInMethods } from "@/components/SignInMethods";
import { Link } from "@/i18n/navigation";
import { routing, type Locale } from "@/i18n/routing";
import { apiFetch, type ProjectOut } from "@/lib/api";
import { requireOnboarded } from "@/lib/session";

export async function generateMetadata({ params }: PageProps<"/[locale]/settings/account">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Account" }))("heading") };
}

/** How you get in, where you are signed in, the language, and the way out for good. */
export default async function AccountPage({ params }: PageProps<"/[locale]/settings/account">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("Account");
  const tc = await getTranslations("CloseAccount");
  const tl = await getTranslations("Locale");
  const own = (await apiFetch<ProjectOut[]>("/projects")).filter((p) => p.role === "owner");
  return (
    <>
      <header className="pagehead">
        <div>
          <h1 className="title">{t("heading")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
      </header>
      <section className="plain setblock">
        <h2>{t("signIn")}</h2>
        <SignInMethods />
      </section>
      <section className="plain setblock">
        <h2>{t("sessions")}</h2>
        <Sessions />
      </section>
      <section className="plain setblock">
        <h2 id="lang-h">{t("language")}</h2>
        <nav className="seg two" aria-labelledby="lang-h">
          {routing.locales.map((l) => (
            <Link key={l} href="/settings/account" locale={l} lang={l} hrefLang={l} scroll={false} aria-current={l === locale ? "true" : undefined}>
              {tl(l)}
            </Link>
          ))}
        </nav>
      </section>
      <section className="plain setblock">
        <h2>{tc("title")}</h2>
        <p className="muted">{tc("lede")}</p>
        <CloseAccount handle={me.handle ?? ""} projects={own.length} brains={own.reduce((n, p) => n + p.brains.length, 0)} />
      </section>
    </>
  );
}
