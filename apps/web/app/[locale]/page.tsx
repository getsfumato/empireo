import { auth } from "@clerk/nextjs/server";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Lockup } from "@/components/brand/Mark";
import { LangSwitch } from "@/components/LangSwitch";
import { Plate } from "@/components/Plate";
import { Link, redirect } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

/** What you do with a brain, in three verbs; each with its engraving and its natural size. */
const BEATS = [
  { key: "gather", art: "judith", width: 800, height: 1106 },
  { key: "share", art: "medusa", width: 800, height: 836 },
  { key: "check", art: "wound", width: 800, height: 800 },
] as const;

/** The landing: brain as a service, said once, then the three things you do with one, then the way in. Signed-in
 * visitors go straight to their projects. Nothing here is a metric, a quote or a customer. */
export default async function HomePage({ params }: PageProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { isAuthenticated } = await auth();
  if (isAuthenticated) redirect({ href: "/projects", locale: locale as Locale });
  const t = await getTranslations("Landing");

  const cta = (
    <div className="cta">
      <Link className="btn lg primary" href="/sign-up">
        {t("signUp")}
      </Link>
      <Link className="btn lg ghost" href="/sign-in">
        {t("signIn")}
      </Link>
    </div>
  );

  return (
    <div className="ui site">
      <header className="nav">
        <Link className="wordmark" href="/" aria-label="empireo">
          <Lockup />
        </Link>
        <span className="spacer" />
        <LangSwitch />
        <Link href="/sign-in">{t("signIn")}</Link>
      </header>
      <main id="main">
        <section className="hero">
          <div className="art">
            <Plate shade />
          </div>
          <div className="copy">
            <h1 className="tag" lang="en">
              {t("title")}
            </h1>
            <p className="lede">{t("lede")}</p>
            {cta}
          </div>
        </section>
        <div className="beats">
          {BEATS.map((beat) => (
            <section className="beat" key={beat.key}>
              <figure className="fig">
                {/* eslint-disable-next-line @next/next/no-img-element -- a line engraving in SVG: nothing to optimise */}
                <img src={`/art/${beat.art}.svg`} alt={t(`beats.${beat.key}.alt`)} width={beat.width} height={beat.height} loading="lazy" decoding="async" />
              </figure>
              <div>
                <h2 className="title">{t(`beats.${beat.key}.title`)}</h2>
                <p className="say">{t(`beats.${beat.key}.say`)}</p>
              </div>
            </section>
          ))}
        </div>
        <section className="close">
          <div className="art">
            <Plate />
          </div>
          <h2 className="title">{t("close")}</h2>
          {cta}
        </section>
      </main>
      <footer className="foot">
        <Lockup />
        <span lang="en">{t("baas")}</span>
        <span>{t("credits")}</span>
        <span className="spacer" />
        <LangSwitch />
        <Link href="/sign-in">{t("signIn")}</Link>
      </footer>
    </div>
  );
}
