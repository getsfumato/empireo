"use client";

import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import type { SubscriptionOut } from "@/lib/api";
import { clientApi } from "@/lib/client-api";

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
 * Cancelling and resuming are here. No price is written on this page: it is Polar's, and it is shown before paying. */
export function Subscription({ subscription, offers, paid }: { subscription: SubscriptionOut | null; offers: string[]; paid: boolean }) {
  const t = useTranslations("Subscription");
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
  const until = subscription?.period_end ? format.dateTime(new Date(subscription.period_end), { dateStyle: "long" }) : null;

  return (
    <section className="plain setblock">
      <h2 ref={section} tabIndex={-1}>
        {t("heading")}
      </h2>
      {paid && !live(subscription) ? (
        <Confirming />
      ) : subscription === null || subscription.over ? (
        <>
          {offers.length === 0 ? (
            <p className="muted">{t("noOffers")}</p>
          ) : (
            <>
              <p className="muted">{t("offersWhy")}</p>
              <ul className="items">
                {offers.map((plan) => (
                  <li key={plan}>
                    <span className="name">
                      <b>{plan}</b>
                    </span>
                    {leave(plan, t("subscribe"), () => void go(plan, "checkout", { plan }))}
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
                {live(subscription) ? (
                  <Chip kind={subscription.cancel_at_period_end ? undefined : "ok"}>{subscription.cancel_at_period_end ? t("ending") : subscription.status === "trialing" ? t("trial") : t("active")}</Chip>
                ) : (
                  <>
                    <Chip kind="warn">{t("attention")}</Chip>
                    <small>{t("attentionWhy", { status: subscription.status })}</small>
                  </>
                )}
              </dd>
            </div>
            {until && live(subscription) ? (
              <div>
                <dt>{subscription.cancel_at_period_end ? t("ends") : t("renews")}</dt>
                <dd>
                  {until}
                  {subscription.cancel_at_period_end ? <small>{t("endsWhy")}</small> : null}
                </dd>
              </div>
            ) : null}
          </dl>
          <div className="formrow">
            {portal(t("manage"))}
            {!live(subscription) ? null : subscription.cancel_at_period_end ? (
              <button className="btn" type="button" onClick={() => void renew(true).then(() => section.current?.focus(), () => {})} disabled={busy !== null && busy !== "renew"} aria-busy={busy === "renew" || undefined}>
                {busy === "renew" ? <Orbit size={18} label="" /> : null}
                <span>{busy === "renew" ? t("resuming") : t("resume")}</span>
              </button>
            ) : (
              <ConfirmAction label={t("cancel")} why={until ? t("cancelWhy", { date: until }) : t("cancelWhyBare")} confirmLabel={t("cancelConfirm")} busyLabel={t("cancelling")} cancelLabel={t("keep")} onConfirm={() => renew(false)} focusAfter={() => section.current?.focus()} disabled={busy !== null} />
            )}
          </div>
        </>
      )}
      {alert.alert}
    </section>
  );
}

/** Back from paying: Polar is asked until it says so, or until waiting longer would tell nothing new. */
function Confirming() {
  const t = useTranslations("Subscription");
  const router = useRouter();
  const [round, setRound] = useState(0);
  const [late, setLate] = useState(false);

  useEffect(() => {
    let gone = false;
    let timer = 0;
    let tries = 0;
    const ask = async () => {
      // a failed try is one more try: the payment does not depend on it
      const now = await clientApi<SubscriptionOut | null>("/me/billing/refresh", { method: "POST" }).catch(() => null);
      if (gone) return;
      if (live(now)) {
        toast({ title: t("confirmed") });
        router.replace("/settings/billing");
      } else if (++tries < TRIES) timer = window.setTimeout(ask, PAUSE_MS);
      else setLate(true);
    };
    void ask();
    return () => {
      gone = true;
      window.clearTimeout(timer);
    };
  }, [round, router, t]);

  if (!late)
    return (
      <p className="installing" role="status">
        <Orbit size={26} label="" />
        <span>{t("confirming")}</span>
      </p>
    );
  return (
    <div className="formrow">
      <p className="notice" role="status">
        {t("late")}
      </p>
      <button
        className="btn"
        type="button"
        onClick={() => {
          setLate(false);
          setRound((n) => n + 1);
        }}
      >
        {t("askAgain")}
      </button>
    </div>
  );
}
