import type { Metadata } from "next";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { LegalNav } from "@/components/LegalPage";
import { PagerStep } from "@/components/PagerStep";
import { Subscription } from "@/components/Subscription";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { apiFetch, type BillingOut } from "@/lib/api";
import { isMonth, kb, monthBeside } from "@/lib/format";
import { isPlan, told } from "@/lib/plans";
import { requireOnboarded } from "@/lib/session";

export async function generateMetadata({ params }: PageProps<"/[locale]/settings/billing">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Billing" }))("heading") };
}

/** The plan, the subscription when billing is on, and what a month measured, by meter and by brain. It states what the
 * API knows: a price is Polar's, and is shown there. */
export default async function BillingPage({ params, searchParams }: PageProps<"/[locale]/settings/billing">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const query = await searchParams;
  const asked = query.month;
  const now = new Date().toISOString().slice(0, 7);
  // a month that has not come is this one
  const data = await apiFetch<BillingOut>(`/me/billing${isMonth(asked) && asked < now ? `?month=${asked}` : ""}`);
  const t = await getTranslations("Billing");
  const tp = await getTranslations("Plans");
  const limits = told(data.limits ?? {});
  const format = await getFormatter();
  const size = (bytes: number) => (bytes ? kb(bytes, locale) : "0 B");
  const first = (data.since ?? me.created_at).slice(0, 7);
  const name = format.dateTime(new Date(`${data.month}-01T00:00:00Z`), { month: "long", year: "numeric", timeZone: "UTC" });
  const href = (month: string) => (month === now ? "/settings/billing" : `/settings/billing?month=${month}`);
  const step = (way: 1 | -1, open: boolean) => (
    <PagerStep href={href(open ? monthBeside(data.month, way) : data.month)} label={way < 0 ? t("previous") : t("next")} icon={way < 0 ? "left" : "right"} open={open} />
  );
  const amount = (unit: string, quantity: number) => (unit === "bytes" ? size(quantity) : format.number(quantity));
  const held = data.held;
  const over = held && held.storage_limit !== null ? held.storage - held.storage_limit : 0;
  const overPrice = held?.over_price ?? null;
  const state = !data.enabled || !held || held.storage_limit === null ? null : held.pays_over ? (over > 0 ? overPrice ? t("overCharged", { amount: size(over), price: format.number(overPrice, { style: "currency", currency: "USD" }) }) : t("over", { amount: size(over) }) : null) : over >= 0 ? t("full") : null;
  const allowed = held?.private_brains_limit ?? null;
  const branchLimit = data.limits?.branches ?? null;
  return (
    <>
      <header className="pagehead">
        <div>
          <h1 className="title">{t("heading")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
      </header>
      <dl className="deflist">
        <div>
          <dt>{t("plan")}</dt>
          <dd>
            {isPlan(data.plan) ? tp(`name.${data.plan}`) : (data.plan ?? t("noPlan"))}
            {data.source ? <small>{t("source", { source: data.source })}</small> : null}
          </dd>
        </div>
        {limits.length ? (
          <div>
            <dt>{t("includes")}</dt>
            <dd>{limits.map(({ name, count }) => tp(`limit.${name}`, { count })).join(" · ")}</dd>
          </div>
        ) : null}
        <div>
          <dt>{t("charges")}</dt>
          <dd>{t(data.enabled ? (data.sandbox ? "chargesTest" : "chargesOn") : data.subscription?.charging && !data.subscription.cancel_at_period_end ? "chargesHeld" : "chargesOff")}</dd>
        </div>
      </dl>
      {data.enabled ? <Subscription subscription={data.subscription} offers={data.offers} yearly={data.yearly ?? []} given={data.source !== null && data.source !== "polar"} paid={query.paid === "1"} /> : null}
      {held ? (
        <section className="plain setblock">
          <h2>{t("held")}</h2>
          <dl className="deflist meters">
            <div>
              <dt>
                {t("storage")}
                <small>{t("storageNote")}</small>
                {state ? <small className="said">{state}</small> : null}
              </dt>
              <dd>
                <b>{size(held.storage)}</b>
                {held.storage_limit !== null ? (
                  <>
                    <small>{t("ofLimit", { limit: size(held.storage_limit) })}</small>
                    <progress max={held.storage_limit || 1} value={Math.min(held.storage, held.storage_limit || 1)} aria-label={t("storage")} />
                  </>
                ) : null}
              </dd>
            </div>
            <div>
              <dt>
                {t("privateBrains")}
                <small>{t("privateBrainsNote")}</small>
              </dt>
              <dd>
                <b>{format.number(held.private_brains)}</b>
                {allowed !== null ? <small>{t("ofLimit", { limit: format.number(allowed) })}</small> : null}
              </dd>
            </div>
          </dl>
          {held.brains.length ? (
            <div className="box">
              <table className="tbl">
                <thead>
                  <tr>
                    <th scope="col">{t("brain")}</th>
                    <th scope="col" className="num">{t("storage")}</th>
                    <th scope="col" className="num">{t("branches")}</th>
                  </tr>
                </thead>
                <tbody>
                  {held.brains.map((b) => (
                    <tr key={`${b.project}/${b.brain}`}>
                      <td><Link href={`/${me.handle}/${b.project}/${b.brain}`}>{`${b.project}/${b.brain}`}</Link></td>
                      <td className="num">{size(b.bytes)}</td>
                      <td className="num">{branchLimit === null ? format.number(b.branches) : t("nOfLimit", { n: b.branches, limit: branchLimit })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      ) : null}
      <section className="plain setblock">
        <div className="monthhead">
          <h2>{t("usage")}</h2>
          <nav className="pager" aria-label={t("months")}>
            <span aria-live="polite">{name}</span>
            {step(-1, data.month > first)}
            {step(1, data.month < now)}
          </nav>
        </div>
        <dl className="deflist meters">
          {data.meters.map((m) => {
            const key = m.name.replace(".", "_") as "registry_egress" | "query_search" | "query_explain";
            return (
              <div key={m.name}>
                <dt>
                  {t(`meter.${key}`)}
                  <small>{t(`meterNote.${key}`)}</small>
                </dt>
                <dd>
                  <b>{amount(m.unit, m.quantity)}</b>
                  {m.limit !== null ? (
                    <>
                      <small>{t("ofLimit", { limit: amount(m.unit, m.limit) })}</small>
                      <progress max={m.limit || 1} value={Math.min(m.quantity, m.limit || 1)} aria-label={t(`meter.${key}`)} />
                    </>
                  ) : m.unit === "bytes" && m.quantity ? (
                    <small>{t("private", { amount: size(m.billable) })}</small>
                  ) : null}
                </dd>
              </div>
            );
          })}
        </dl>
      </section>
      <section className="plain setblock">
        <h2>{t("byBrain")}</h2>
        {data.brains.length === 0 ? (
          <p className="muted">{t("nothing", { month: name })}</p>
        ) : (
          <div className="box">
            <table className="tbl">
              <thead>
                <tr>
                  <th scope="col">{t("brain")}</th>
                  <th scope="col" className="num">{t("downloaded")}</th>
                  <th scope="col" className="num">{t("queries")}</th>
                </tr>
              </thead>
              <tbody>
                {data.brains.map((b) => (
                  <tr key={`${b.project}/${b.brain}`}>
                    <td>{b.brain ? <Link href={`/${me.handle}/${b.project}/${b.brain}`}>{`${b.project}/${b.brain}`}</Link> : <span className="muted">{t("deleted")}</span>}</td>
                    <td className="num">{size(b.egress)}</td>
                    <td className="num">{format.number(b.queries)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <LegalNav />
    </>
  );
}
