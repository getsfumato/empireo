import type { Metadata } from "next";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { Icon } from "@/components/Icon";
import { LinkPending } from "@/components/LinkPending";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { apiFetch, type BillingOut } from "@/lib/api";
import { isMonth, kb, monthBeside } from "@/lib/format";
import { requireOnboarded } from "@/lib/session";

export async function generateMetadata({ params }: PageProps<"/[locale]/settings/billing">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Billing" }))("heading") };
}

const size = (bytes: number) => (bytes ? kb(bytes) : "0 B");

/** The plan and what a month measured, by meter and by brain. It states what the API knows: no price, and no way to pay
 * or cancel while there is nothing to pay or cancel. */
export default async function BillingPage({ params, searchParams }: PageProps<"/[locale]/settings/billing">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const asked = (await searchParams).month;
  const data = await apiFetch<BillingOut>(`/me/billing${isMonth(asked) ? `?month=${asked}` : ""}`);
  const t = await getTranslations("Billing");
  const format = await getFormatter();
  const now = new Date().toISOString().slice(0, 7);
  const first = (data.since ?? me.created_at).slice(0, 7);
  const name = format.dateTime(new Date(`${data.month}-01T00:00:00Z`), { month: "long", year: "numeric", timeZone: "UTC" });
  const href = (month: string) => (month === now ? "/settings/billing" : `/settings/billing?month=${month}`);
  const step = (way: 1 | -1, open: boolean) => {
    const icon = <Icon name={way < 0 ? "left" : "right"} size={14} />;
    const label = way < 0 ? t("previous") : t("next");
    return open ? (
      <Link className="btn sm sq" href={href(monthBeside(data.month, way))} aria-label={label} title={label} scroll={false}>
        {icon}
        <LinkPending />
      </Link>
    ) : (
      <button className="btn sm sq" type="button" aria-label={label} disabled>
        {icon}
      </button>
    );
  };
  const amount = (unit: string, quantity: number) => (unit === "bytes" ? size(quantity) : format.number(quantity));
  return (
    <>
      <header className="pagehead">
        <div>
          <h1 className="title">{t("heading")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
      </header>
      <dl className="facts">
        <div>
          <dt>{t("plan")}</dt>
          <dd>{data.plan ?? t("noPlan")}</dd>
        </div>
        <div>
          <dt>{t("charges")}</dt>
          <dd>{data.enabled ? t("chargesOn") : t("chargesOff")}</dd>
        </div>
      </dl>
      <section className="plain setblock">
        <div className="monthhead">
          <h2>{t("usage")}</h2>
          <nav className="pager" aria-label={t("months")}>
            <span aria-live="polite">{name}</span>
            {step(-1, data.month > first)}
            {step(1, data.month < now)}
          </nav>
        </div>
        <dl className="facts meters">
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
    </>
  );
}
