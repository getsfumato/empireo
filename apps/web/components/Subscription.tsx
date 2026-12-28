"use client";

import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import type { SubscriptionOut } from "@/lib/api";
import { ClientApiError, clientApi } from "@/lib/client-api";
import { usd } from "@/lib/format";
import { CATALOGUE, isPlan, told } from "@/lib/plans";

import { Orbit } from "./brand/Orbit";
import { Chip } from "./Chip";
import { ConfirmAction } from "./ConfirmAction";
import { useFieldError } from "./FieldError";
import { toast } from "./ui/toast";
import { useApiError } from "./useApiError";

const live = (s: SubscriptionOut | null) => s !== null && ["active", "trialing"].includes(s.status);

/** How long the page waits for a payment just made: Polar confirms it in seconds. */
const TRIES = 8;
const PAUSE_MS = 2500;

/** The subscription, which Polar holds: choosing a plan and paying happen there, and so do the card and the invoices.
 * Cancelling and resuming are here. The price beside an offer is the catalogue's; Polar shows its own, with taxes, before
 * paying. */
export function Subscription({ subscription, offers, yearly = [], given, paid }: { subscription: SubscriptionOut | null; offers: string[]; yearly?: string[]; given: boolean; paid: boolean }) {
  const t = useTranslations("Subscription");
  const tp = useTranslations("Plans");
  const locale = useLocale();
  const router = useRouter();
  const format = useFormatter();
  const apiError = useApiError();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const alert = useFieldError(error);
  const section = useRef<HTMLHeadingElement>(null);

  // back from Polar with the browser's own button, the page returns as it was left: still on its way
  useEffect(() => {
    const back = (event: PageTransitionEvent) => event.persisted && setBusy(null);
    window.addEventListener("pageshow", back);
    return () => window.removeEventListener("pageshow", back);
  }, []);

  /** Leaves for a page of Polar's. */
  async function go(what: string, path: string, body: object) {
    if (busy) return;
    setBusy(what);
    setError(null);
    try {
      const { url } = await clientApi<{ url: string }>(`/me/billing/${path}`, { method: "POST", body: JSON.stringify({ ...body, locale }) });
      window.location.assign(url);
    } catch (err) {
      setError(apiError(err));
      setBusy(null);
    }
  }

  async function renew(on: boolean) {
    if (busy) return;
    setBusy("renew");
    setError(null);
    try {
      await clientApi(`/me/billing/${on ? "resume" : "cancel"}`, { method: "POST" });
      toast({ title: on ? t("resumed") : t("cancelled") });
      router.refresh();
    } catch (err) {
      setError(apiError(err));
      // Polar knew something this page did not: show it, under the reason
      if (err instanceof ClientApiError && err.code === "not_subscribed") router.refresh();
      throw err;
    } finally {
      setBusy(null);
    }
  }

  const leave = (what: string, label: string, onClick: () => void) => (
    <button className="btn" type="button" onClick={onClick} disabled={busy !== null && busy !== what} aria-busy={busy === what || undefined}>
      {busy === what ? <Orbit size={18} label="" /> : null}
      <span>{busy === what ? t("opening") : label}</span>
    </button>
  );
  const portal = (label: string) => leave("portal", label, () => void go("portal", "portal", {}));
  const open = subscription?.over ? null : subscription;
  const until = subscription?.period_end ? format.dateTime(new Date(subscription.period_end), { dateStyle: "long" }) : null;

  return (
    <section className="plain setblock">
      <h2 ref={section} tabIndex={-1}>
        {t("heading")}
      </h2>
      {paid && open === null ? (
        <Confirming onLeave={() => section.current?.focus()} />
      ) : open === null ? (
        <>
          {offers.length === 0 ? (
            <p className="muted">{t(given ? "given" : "noOffers")}</p>
          ) : (
            <>
              <p className="muted">{t("offersWhy")}</p>
              <ul className="items">
                {offers.map((plan) => (
                  <li key={plan}>
                    <span className="name">
                      <b>{isPlan(plan) ? tp(`name.${plan}`) : plan}</b>
                      <Offer plan={plan} yearly={yearly.includes(plan)} />
                    </span>
                    {yearly.includes(plan) ? (
                      <>
                        {leave(`${plan} month`, t("byMonth"), () => void go(`${plan} month`, "checkout", { plan, every: "month" }))}
                        {leave(`${plan} year`, t("byYear"), () => void go(`${plan} year`, "checkout", { plan, every: "year" }))}
                      </>
                    ) : (
                      leave(plan, t("subscribe"), () => void go(plan, "checkout", { plan }))
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
          {subscription ? <div className="formrow">{portal(t("invoices"))}</div> : null}
        </>
      ) : (
        <>
          <dl className="deflist">
            <div>
              <dt>{t("status")}</dt>
              <dd>
                {live(open) ? (
                  <Chip kind={open.cancel_at_period_end ? undefined : "ok"}>{open.cancel_at_period_end ? t("ending") : open.status === "trialing" ? t("trial") : t("active")}</Chip>
                ) : (
                  <>
                    <Chip kind="warn">{t("attention")}</Chip>
                    <small>{t(open.status === "past_due" ? "pastDue" : "attentionWhy", { status: open.status })}</small>
                  </>
                )}
              </dd>
            </div>
            {until && open.charging ? (
              <div>
                <dt>{open.cancel_at_period_end ? t("ends") : t("renews")}</dt>
                <dd>
                  {until}
                  {open.cancel_at_period_end && live(open) ? <small>{t("endsWhy")}</small> : null}
                </dd>
              </div>
            ) : null}
          </dl>
          <div className="formrow">
            {portal(t("manage"))}
            {!open.charging ? null : open.cancel_at_period_end ? (
              <button className="btn" type="button" onClick={() => void renew(true).then(() => section.current?.focus(), () => {})} disabled={busy !== null && busy !== "renew"} aria-busy={busy === "renew" || undefined}>
                {busy === "renew" ? <Orbit size={18} label="" /> : null}
                <span>{busy === "renew" ? t("resuming") : t("resume")}</span>
              </button>
            ) : (
              <ConfirmAction label={t("cancel")} why={[!live(open) ? t("cancelWhyUnpaid") : until ? t("cancelWhy", { date: until }) : t("cancelWhyBare"), open.metered ? t("cancelWhyStorage") : ""].filter(Boolean).join(" ")} confirmLabel={t("cancelConfirm")} busyLabel={t("cancelling")} cancelLabel={t("keep")} onConfirm={() => renew(false)} focusAfter={() => section.current?.focus()} disabled={busy !== null} />
            )}
          </div>
        </>
      )}
      {alert.alert}
    </section>
  );
}

/** What an offer costs and gives, from the catalogue. */
function Offer({ plan, yearly }: { plan: string; yearly: boolean }) {
  const t = useTranslations("Plans");
  const locale = useLocale();
  const known = CATALOGUE.plans.find((p) => p.id === plan);
  if (!known) return null;
  return <span className="detail">{[t(yearly ? "monthlyOrYearly" : "monthly", { price: usd(known.month, locale), year: usd(known.year, locale) }), ...told(known.limits).map(({ name, count }) => t(`limit.${name}`, { count }))].join(" · ")}</span>;
}

/** Back from paying: Polar is asked until it says so, or until waiting longer would tell nothing new. The button stays
 * where it was while it asks again, so the reader keeps their place. */
function Confirming({ onLeave }: { onLeave: () => void }) {
  const t = useTranslations("Subscription");
  const apiError = useApiError();
  const router = useRouter();
  const [round, setRound] = useState(0);
  const [asking, setAsking] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const said = useRef(apiError);
  useEffect(() => {
    said.current = apiError;
  });

  useEffect(() => {
    let gone = false;
    let timer = 0;
    let tries = 0;
    const ask = async () => {
      let failed: string | null = null;
      // a failed try is one more try: the payment does not depend on it
      const now = await clientApi<SubscriptionOut | null>("/me/billing/refresh", { method: "POST" }).catch((err: unknown) => {
        failed = said.current(err);
        return null;
      });
      if (gone) return;
      if (now && !now.over) {
        if (live(now)) toast({ title: t("confirmed") });
        router.replace("/settings/billing");
      } else if (++tries < TRIES) timer = window.setTimeout(ask, PAUSE_MS);
      else {
        setError(failed);
        setAsking(false);
      }
    };
    void ask();
    return () => {
      gone = true;
      window.clearTimeout(timer);
    };
  }, [round, router, t]);

  return (
    <>
      <div role="status">
        {asking ? (
          <p className="installing">
            <Orbit size={26} label="" />
            <span>{t("confirming")}</span>
          </p>
        ) : (
          <p className="notice">{error ? t("lateFailed") : t("late")}</p>
        )}
      </div>
      {asking && round === 0 ? null : (
        <div className="formrow">
          <button
            className="btn"
            type="button"
            aria-disabled={asking || undefined}
            aria-busy={asking || undefined}
            onClick={() => {
              if (asking) return;
              setAsking(true);
              setRound((n) => n + 1);
            }}
          >
            {t("askAgain")}
          </button>
          <Link className="btn quiet" href="/settings/billing" onClick={onLeave}>
            {t("notPaid")}
          </Link>
        </div>
      )}
    </>
  );
}
