import type { Metadata } from "next";
import { getFormatter, getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { applying, FACTS, filled, isDraft, LEGAL_DOCS, TEXTS, type LegalDoc } from "@/lib/legal";

import { Lockup } from "./brand/Mark";
import { Icon } from "./Icon";
import { LangSwitch } from "./LangSwitch";

export function legalMetadata(locale: Locale, doc: LegalDoc): Metadata {
  const { title, lede } = TEXTS[locale][doc];
  return { title, description: lede, ...(isDraft() ? { robots: { index: false, follow: false } } : {}) };
}

/** The terms, the privacy policy or the refund policy (lib/legal), in the frame of a page read without an account. */
export async function LegalPage({ locale, doc }: { locale: Locale; doc: LegalDoc }) {
  const t = await getTranslations({ locale, namespace: "Legal" });
  const format = await getFormatter({ locale });
  const { title, lede, sections } = TEXTS[locale][doc];
  return (
    <div className="ui app">
      <header className="top">
        <Link className="wordmark" href="/" aria-label="Empireo">
          <Lockup />
        </Link>
        <span className="spacer" />
        <LangSwitch />
      </header>
      <main id="main" className="legal">
        <header className="pagehead">
          <div>
            <h1 className="title">{title}</h1>
            <p className="read">{lede}</p>
            {FACTS.effective && !isDraft() ? <p className="muted">{t("effective", { date: format.dateTime(new Date(`${FACTS.effective}T00:00:00Z`), { dateStyle: "long", timeZone: "UTC" }) })}</p> : null}
          </div>
        </header>
        {isDraft() ? (
          <div className="notice alert">
            <Icon name="warn" size={16} />
            <b>{t("draft")}</b>
            <p>{t("draftWhy")}</p>
          </div>
        ) : null}
        {sections.map((section) => (
          <section key={section.title}>
            <h2>{section.title}</h2>
            {section.body.map((said, i) =>
              typeof said === "string" ? (
                <p key={i}>{filled(said)}</p>
              ) : (
                <ul key={i}>
                  {applying(said).map((item) => (
                    <li key={item}>{filled(item)}</li>
                  ))}
                </ul>
              ),
            )}
          </section>
        ))}
        <nav className="others" aria-label={t("others")}>
          {LEGAL_DOCS.filter((other) => other !== doc).map((other) => (
            <Link key={other} href={`/${other}`}>
              {TEXTS[locale][other].title}
            </Link>
          ))}
        </nav>
      </main>
    </div>
  );
}

/** The same links under a page of the app, as a landmark of their own. */
export async function LegalNav() {
  if (isDraft()) return null;
  const t = await getTranslations("Legal");
  return (
    <nav className="legallinks" aria-label={t("others")}>
      <LegalLinks />
    </nav>
  );
}

/** The links to the three pages, once they are more than a draft. */
export async function LegalLinks() {
  if (isDraft()) return null;
  const t = await getTranslations("Legal");
  return LEGAL_DOCS.map((doc) => (
    <Link key={doc} href={`/${doc}`}>
      {t(doc)}
    </Link>
  ));
}
