"use client";

import { useClerk, useReverification } from "@clerk/nextjs";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { cancelled, clerkMessage } from "@/lib/clerk-errors";
import { ClientApiError, clientApi } from "@/lib/client-api";

import { Orbit } from "./brand/Orbit";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";

/** What Clerk's hook reads as "ask who it is, then try again". */
const ASK_AGAIN = { clerk_error: { type: "forbidden", reason: "reverification-error", metadata: { reverification: { level: "multi_factor", afterMinutes: 10 } } } } as const;

/** Closing the account: what goes with it, the handle typed to show it is meant, and a recent sign-in, which the API
 * demands and Clerk's window asks for. */
export function CloseAccount({ handle, projects, brains }: { handle: string; projects: number; brains: number }) {
  const t = useTranslations("CloseAccount");
  const tc = useTranslations("Common");
  const locale = useLocale();
  const clerk = useClerk();
  const apiError = useApiError();
  const [asking, setAsking] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const field = useFieldError(error);
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const opened = useRef(false);
  useEffect(() => {
    if (asking) input.current?.focus();
    else if (opened.current) trigger.current?.focus();
    opened.current = asking;
  }, [asking]);

  const close = useReverification(async () => {
    try {
      await clientApi<void>("/me", { method: "DELETE", body: JSON.stringify({ handle }) });
      return null;
    } catch (err) {
      if (err instanceof ClientApiError && err.code === "reverification_required") return ASK_AGAIN;
      throw err;
    }
  });

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || typed.trim() !== handle) return;
    setBusy(true);
    setError(null);
    try {
      // Clerk's hook asks once; refused a second time, it hands back the refusal instead of throwing it
      if (await close()) throw new ClientApiError(403, "reverification_required", "sign in again");
    } catch (err) {
      const said = clerkMessage(err);
      setError(cancelled(err) ? t("notConfirmed") : said ? t("refused", { message: said }) : apiError(err));
      setBusy(false);
      return;
    }
    // the session names nobody now: leave with a full load, whatever Clerk says to a sign-out it cannot place
    await clerk.signOut().catch(() => {});
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a client navigation would keep pages read as this person
    window.location.assign(`/${locale}`);
  }

  const leave = () => {
    setAsking(false);
    setTyped("");
    setError(null);
  };

  if (!asking)
    return (
      <div className="formrow">
        <button ref={trigger} className="btn" type="button" onClick={() => setAsking(true)}>
          {t("open")}
        </button>
      </div>
    );
  return (
    <form className="form closing" aria-describedby="losses" onSubmit={submit} onKeyDown={(e) => e.key === "Escape" && !busy && leave()}>
      <ul className="losses" id="losses">
        <li>{t("losesProjects", { projects, brains })}</li>
        <li>{t("losesKeys")}</li>
        <li>{t("losesHandle", { handle })}</li>
        <li>{t("keeps")}</li>
      </ul>
      <label className="field short">
        <span>{t.rich("type", { handle: () => <code>{handle}</code> })}</span>
        <input ref={input} type="text" className="mono" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoCapitalize="none" spellCheck={false} aria-invalid={field.invalid["aria-invalid"]} aria-describedby={["losses", field.invalid["aria-describedby"]].filter(Boolean).join(" ")} />
      </label>
      {field.alert}
      <div className="formrow">
        <button className="btn danger" type="submit" disabled={typed.trim() !== handle && !busy} aria-busy={busy || undefined}>
          {busy ? <Orbit size={18} label="" /> : null}
          <span>{busy ? t("closing") : t("confirm")}</span>
        </button>
        <button className="btn quiet" type="button" onClick={leave} disabled={busy}>
          {tc("cancel")}
        </button>
      </div>
    </form>
  );
}
