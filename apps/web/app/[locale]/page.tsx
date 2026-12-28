import { auth } from "@clerk/nextjs/server";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Lockup } from "@/components/brand/Mark";
import { LandingTabs, type LandingTab } from "@/components/LandingTabs";
import { LangSwitch } from "@/components/LangSwitch";
import { LegalLinks } from "@/components/LegalPage";
import { Plate } from "@/components/Plate";
import { Link, redirect } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { usd } from "@/lib/format";
import { CATALOGUE, told } from "@/lib/plans";

/** The example on this page is invented and says so in its caption: a support team's handbook. No name, digest or
 * count here belongs to a real brain, a real customer or a metric. */
const BRAIN = { owner: "nordia", project: "support", name: "handbook", snapshots: 24 };
const MODULES = [
  { key: "canonical", blocks: 38 },
  { key: "episodic", blocks: 14 },
  { key: "semantic", blocks: 212 },
  { key: "procedural", blocks: 27 },
  { key: "provenance", blocks: 506 },
] as const;
const COMMITS = [
  { digest: "c41e09a7", state: "authorized", blocks: 797, when: "2026-11-30T15:04:00Z" },
  { digest: "7d2b5f13", state: "authorized", blocks: 781, when: "2026-11-24T10:41:00Z" },
  { digest: "e9a06c58", state: "authorized", blocks: 764, when: "2026-11-17T09:12:00Z" },
  { digest: "3f8817d2", state: "unsigned", blocks: 752, when: "2026-11-10T16:27:00Z" },
  { digest: "a05c9e41", state: "authorized", blocks: 740, when: "2026-11-03T11:55:00Z" },
] as const;
const BLOCK_WHEN = "2026-11-17T09:12:00Z";

/** The three ways to host: who keeps the brains and who runs the runtime that answers from them. Each with its
 * engraving and the engraving's natural size. */
const WAYS = [
  { key: "all", plan: "complete", art: "judith", width: 800, height: 1106, brains: "empireo", runtime: "empireo" },
  { key: "brains", plan: "registry", art: "medusa", width: 800, height: 836, brains: "empireo", runtime: "yours" },
  { key: "runtime", plan: "runtime", art: "wound", width: 800, height: 800, brains: "yours", runtime: "empireo" },
] as const;

/** The landing: Empireo hosts your knowledge. The first screen says it and shows an example brain as the app shows
 * one; then the three ways to host, the plans (lib/plans.json) and the way in. Signed-in
 * visitors go straight to their projects. */
export default async function HomePage({ params }: PageProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { isAuthenticated } = await auth();
  if (isAuthenticated) redirect({ href: "/projects", locale: locale as Locale });
  const t = await getTranslations("Landing");
  const tp = await getTranslations("Plans");
  const when = new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

  const tabs: LandingTab[] = [
    { key: "brain", label: t("demo.tabs.brain") },
    { key: "history", label: t("demo.tabs.history") },
    { key: "block", label: t("demo.tabs.block") },
  ];

  return (
    <div className="ui site" data-show="brain">
      <header className="nav">
        <Link className="wordmark" href="/" aria-label="Empireo">
          <Lockup />
        </Link>
        <a className="opt" href="#pricing">{t("pricing.nav")}</a>
        <span className="spacer" />
        <LangSwitch />
        <Link href="/sign-in">{t("signIn")}</Link>
        <Link className="btn primary" href="/sign-up">
          {t("signUp")}
        </Link>
      </header>
      <main id="main">
        <section className="hero">
          <div className="herotop">
            <div className="art">
              <Plate shade />
            </div>
            <div className="copy rise">
              <h1 className="tag">{t("title")}</h1>
              <p className="lede">{t("lede")}</p>
              <div className="cta">
                <Link className="btn lg primary" href="/sign-up">
                  {t("signUp")}
                </Link>
                <a className="btn lg" href="#pricing">
                  {t("pricing.see")}
                </a>
              </div>
            </div>
          </div>
          <figure className="demo">
            <div className="demohead">
              <span className="path">
                {BRAIN.owner} <i>/</i> {BRAIN.project} <i>/</i> <b>{BRAIN.name}</b>
              </span>
              <span className="chip">{t("demo.public")}</span>
              <span className="spacer" />
              <span className="demonote">{t("demo.snapshots", { count: BRAIN.snapshots })}</span>
            </div>
            <LandingTabs label={t("demo.tabs.label")} tabs={tabs} />
            <div className="view brain" role="tabpanel" id="demo-view-brain" aria-labelledby="demo-tab-brain">
              <div className="verdicts">
                <div>
                  <p className="k">
                    {t("demo.integrity")} <span className="chip ok">{t("demo.intact")}</span>
                  </p>
                  <p className="why">{t("demo.integrityWhy")}</p>
                </div>
                <div>
                  <p className="k">
                    {t("demo.authenticity")} <span className="chip ok">authorized</span>
                  </p>
                  <p className="why">{t("demo.authenticityWhy")}</p>
                </div>
              </div>
              <ul className="rows">
                {MODULES.map((m) => (
                  <li key={m.key}>
                    <b lang="en">{m.key}</b>
                    <span>{t(`demo.modules.${m.key}`)}</span>
                    <span className="num">{t("demo.blocks", { count: m.blocks })}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="view history" role="tabpanel" id="demo-view-history" aria-labelledby="demo-tab-history">
              <ul className="rows">
                {COMMITS.map((c, i) => (
                  <li key={c.digest}>
                    <b className="mono">{c.digest}</b>
                    <span>
                      <span className={c.state === "authorized" ? "chip ok" : "chip warn"}>{c.state}</span>
                      {i === 0 ? <span className="chip">head</span> : null}
                    </span>
                    <span className="num">
                      {t("demo.blocks", { count: c.blocks })} · <time dateTime={c.when}>{when.format(new Date(c.when))}</time>
                    </span>
                  </li>
                ))}
              </ul>
              <p className="viewnote">{t("demo.historyNote")}</p>
            </div>
            <div className="view fact" role="tabpanel" id="demo-view-block" aria-labelledby="demo-tab-block">
              <div className="evidence">
                <p className="k">
                  <span className="chip">semantic</span> <span className="chip">fact</span> <span className="mono">5b1e7c9024ad</span>
                </p>
                <p className="statement">{t("demo.statement")}</p>
                <p className="why">
                  {t("demo.cites")} <span className="mono">refund-policy.pdf</span> · application/pdf · 212 KB · {t("demo.signedBy")} @nordia
                </p>
              </div>
              <ul className="rows" lang="en">
                <li>
                  <b>derivation</b>
                  <span>
                    <span className="mono">d27a41f6</span> · {t("demo.derived")} <span className="mono">90be3c15</span>
                  </span>
                  <span className="num">
                    <time dateTime={BLOCK_WHEN}>{when.format(new Date(BLOCK_WHEN))}</time>
                  </span>
                </li>
                <li>
                  <b>validation</b>
                  <span>
                    <span className="mono">6c03e8b9</span> <span className="chip ok">validated</span>
                  </span>
                  <span className="num">
                    <time dateTime={BLOCK_WHEN}>{when.format(new Date(BLOCK_WHEN))}</time>
                  </span>
                </li>
              </ul>
              <p className="viewnote">{t("demo.blockNote")}</p>
            </div>
            <figcaption>{t("demo.caption")}</figcaption>
          </figure>
        </section>

        <section className="steps" aria-labelledby="ways-title">
          <h2 id="ways-title" className="sect title">
            {t("ways.title")}
          </h2>
          <p className="sectlede">{t("ways.lede")}</p>
          <ul>
            {WAYS.map((way) => (
              <li className="step" key={way.key}>
                <figure>
                  <div className="fig" role="img" aria-label={t(`ways.${way.key}.alt`)} style={{ "--art": `url(/art/${way.art}.svg)`, "--ratio": `${way.width} / ${way.height}` } as React.CSSProperties} />
                </figure>
                <div className="say">
                  <h3>{t(`ways.${way.key}.title`)}</h3>
                  {CATALOGUE.plans.find((p) => p.id === way.plan)?.available ? null : <span className="chip">{t("pricing.soon")}</span>}
                  <p>{t(`ways.${way.key}.say`)}</p>
                </div>
                <dl className="facts">
                  <dt>{t("ways.brainsLabel")}</dt>
                  <dd>
                    <span className={way.brains === "empireo" ? "chip host" : "chip"}>{way.brains === "empireo" ? "Empireo" : t("ways.yoursBrains")}</span>
                  </dd>
                  <dt>{t("ways.runtimeLabel")}</dt>
                  <dd>
                    <span className={way.runtime === "empireo" ? "chip host" : "chip"}>{way.runtime === "empireo" ? "Empireo" : t("ways.yoursRuntime")}</span>
                  </dd>
                </dl>
              </li>
            ))}
          </ul>
        </section>

        <section className="pricing" id="pricing" aria-labelledby="pricing-title">
          <h2 id="pricing-title" className="sect title">
            {t("pricing.title")}
          </h2>
          <p className="sectlede">{t("pricing.lede")}</p>
          <ul className="tiers">
            {CATALOGUE.plans.map((plan) => (
              <li className="tier" key={plan.id}>
                <h3>
                  {tp(`name.${plan.id}`)} {plan.available ? null : <span className="chip">{t("pricing.soon")}</span>}
                </h3>
                <p className="price">
                  <b>{usd(plan.month, locale)}</b> <span>{t("pricing.per")}</span>
                </p>
                <p className="year">{plan.year ? t("pricing.year", { price: usd(plan.year, locale) }) : t("pricing.forever")}</p>
                <p className="what">{t(`pricing.say.${plan.id}`)}</p>
                <ul className="has">
                  {told(plan.limits).map(({ name, count }) => (
                    <li key={name}>{tp(`limit.${name}`, { count })}</li>
                  ))}
                  {plan.id === "free" ? <li>{t("pricing.stop")}</li> : null}
                  {plan.id === "registry" ? <li>{t("pricing.over", { price: usd(CATALOGUE.over.storage_gb!, locale) })}</li> : null}
                </ul>
                {plan.available ? (
                  <Link className="btn" href="/sign-up">
                    {t("signUp")}
                  </Link>
                ) : null}
              </li>
            ))}
          </ul>
          <h3 className="beyond">{t("pricing.more")}</h3>
          <dl className="extras">
            {CATALOGUE.addons.map((addon) => (
              <div key={addon.id}>
                <dt>
                  {t(`pricing.addon.${addon.id}`)} {addon.available ? null : <span className="chip">{t("pricing.soon")}</span>}
                </dt>
                <dd>{told(addon.limits).map(({ name, count }) => tp(`limit.${name}`, { count })).join(" · ")}</dd>
                <dd className="cost">{t("pricing.plus", { price: usd(addon.month, locale) })}</dd>
              </div>
            ))}
            <div>
              <dt>{t("pricing.dedicated")}</dt>
              <dd className="cost">{t("pricing.dedicatedPrice", { price: usd(CATALOGUE.dedicated_from, locale) })}</dd>
            </div>
          </dl>
        </section>

        <section className="close">
          <div className="art">
            <Plate />
          </div>
          <h2 className="title">{t("close")}</h2>
          <div className="cta">
            <Link className="btn lg primary" href="/sign-up">
              {t("signUp")}
            </Link>
            <Link className="btn lg" href="/sign-in">
              {t("signIn")}
            </Link>
          </div>
        </section>
      </main>
      <footer className="foot">
        <Lockup />
        <span lang="en">{t("baas")}</span>
        <span>{t("credits")}</span>
        <LegalLinks />
        <span className="spacer" />
        <LangSwitch />
        <Link href="/sign-in">{t("signIn")}</Link>
      </footer>
    </div>
  );
}
