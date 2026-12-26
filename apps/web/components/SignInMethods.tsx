"use client";

import { useClerk, useReverification, useUser } from "@clerk/nextjs";
import { useFormatter, useNow, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { atClerk, cancelled, clerkMessage } from "@/lib/clerk-errors";
import { ClientApiError } from "@/lib/client-api";

import { Chip } from "./Chip";
import { ConfirmAction } from "./ConfirmAction";
import { useFieldError } from "./FieldError";
import { SkBoxRows } from "./SkRows";
import { useApiError } from "./useApiError";

type User = NonNullable<ReturnType<typeof useUser>["user"]>;
type Session = Awaited<ReturnType<User["getSessions"]>>[number];

/** How this person signs in. Clerk holds all of it, and Clerk's own window changes it: Empireo has no login flow and
 * never sees a password. */
export function SignInMethods() {
  const t = useTranslations("Account");
  const { isLoaded, user } = useUser();
  const clerk = useClerk();
  if (!isLoaded || !user) return <SkBoxRows rows={4} label={t("loading")} />;
  const accounts = user.externalAccounts.map((a) => `${a.providerTitle()}${a.username ? ` (${a.username})` : a.emailAddress ? ` (${a.emailAddress})` : ""}`);
  const rows = [
    { name: t("email"), value: user.primaryEmailAddress?.emailAddress ?? t("noEmail") },
    { name: t("connected"), value: accounts.length ? accounts.join(", ") : t("none") },
    { name: t("password"), value: user.passwordEnabled ? t("set") : t("notSet") },
    { name: t("passkeys"), value: user.passkeys.length ? t("passkeysCount", { n: user.passkeys.length }) : t("none") },
    { name: t("twoStep"), value: user.twoFactorEnabled ? t("on") : t("off") },
  ];
  return (
    <>
      <dl className="deflist">
        {rows.map((row) => (
          <div key={row.name}>
            <dt>{row.name}</dt>
            <dd className="wrap">{row.value}</dd>
          </div>
        ))}
      </dl>
      <div className="formrow">
        <button className="btn" type="button" onClick={() => clerk.openUserProfile()} aria-haspopup="dialog">
          {t("manage")}
        </button>
      </div>
    </>
  );
}

/** Where the account is signed in, the present browser first. Any other one can be signed out from here. */
export function Sessions() {
  const t = useTranslations("Account");
  const { isLoaded, user } = useUser();
  const { session: current } = useClerk();
  const format = useFormatter();
  const now = useNow();
  const apiError = useApiError();
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState<{ id: string; message: string } | null>(null);
  const row = useFieldError(error?.message ?? null);
  const list = useRef<HTMLUListElement>(null);
  const revoke = useReverification((session: Session) => session.revoke());

  const currentId = current?.id;
  useEffect(() => {
    if (!user || !currentId) return;
    let gone = false;
    user
      .getSessions()
      .then((all) => {
        if (gone) return;
        // Clerk answers a read that failed with an empty list; the one being used is always in a true one
        if (all.some((s) => s.id === currentId)) setSessions(all.filter((s) => s.status === "active"));
        else setFailed(true);
      })
      .catch(() => !gone && setFailed(true));
    return () => {
      gone = true;
    };
  }, [user, currentId]);

  if (failed) return <p className="notice">{t("sessionsFailed")}</p>;
  if (!isLoaded || !sessions) return <SkBoxRows rows={2} label={t("loading")} />;
  const here = (s: Session) => s.id === current?.id;
  const ordered = [...sessions].sort((a, b) => Number(here(b)) - Number(here(a)) || b.lastActiveAt.getTime() - a.lastActiveAt.getTime());
  const nameOf = (s: Session) => [s.latestActivity.browserName, s.latestActivity.deviceType].filter(Boolean).join(" · ") || t("unknownDevice");

  async function end(session: Session) {
    setError(null);
    try {
      const ended = await atClerk(() => revoke(session));
      // refused again after the reader confirmed who they are, Clerk's hook hands back the refusal instead of throwing
      if (ended?.status !== "revoked") throw new ClientApiError(403, "reverification_required", "the session is still open");
      setSessions((all) => all?.filter((s) => s.id !== session.id) ?? null);
    } catch (err) {
      if (!cancelled(err)) {
        const said = clerkMessage(err);
        setError({ id: session.id, message: said ? t("refused", { message: said }) : apiError(err) });
      }
      throw err;
    }
  }

  return (
    <ul className="items" ref={list} tabIndex={-1} aria-label={t("sessions")}>
      {ordered.map((s) => {
        const place = [s.latestActivity.city, s.latestActivity.country].filter(Boolean).join(", ");
        return (
          <li key={s.id}>
            <span className="name">
              <b>{nameOf(s)}</b>
              {here(s) ? <Chip>{t("thisDevice")}</Chip> : null}
              <span className="detail">{[place, here(s) ? t("activeNow") : t("active", { when: format.relativeTime(s.lastActiveAt, now) })].filter(Boolean).join(" · ")}</span>
            </span>
            {here(s) ? null : (
              <ConfirmAction
                label={t("signOutDevice")}
                labelNamed={t("signOutNamed", { device: nameOf(s) })}
                why={t("signOutWhy")}
                confirmLabel={t("signOutDevice")}
                busyLabel={t("signingOut")}
                onConfirm={() => end(s)}
                focusAfter={() => list.current?.focus()}
              />
            )}
            {error?.id === s.id ? row.alert : null}
          </li>
        );
      })}
    </ul>
  );
}
