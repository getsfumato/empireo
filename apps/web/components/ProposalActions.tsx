"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import type { ProposalOut } from "@/lib/api";
import { clientApi } from "@/lib/client-api";
import { pollDelay, worthRetrying } from "@/lib/polling";

import { Orbit } from "./brand/Orbit";
import { ConfirmAction } from "./ConfirmAction";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";

/** Re-plan and close, and a poll while the plan runs: the page refreshes when the state settles. */
export function ProposalActions({ apiPath, number, state, canAct }: { apiPath: string; number: number; state: ProposalOut["state"]; canAct: boolean }) {
  const t = useTranslations("Proposals");
  const apiError = useApiError();
  const router = useRouter();
  const [busy, setBusy] = useState<"plan" | "close" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const field = useFieldError(error);
  // the wait for the plan ended without an answer: said here, with a way to ask again
  const [refused, setRefused] = useState<string | null>(null);
  const [checks, setChecks] = useState(0);
  const waiting = useFieldError(refused);
  const apiErrorRef = useRef(apiError);
  useEffect(() => {
    apiErrorRef.current = apiError;
  });

  useEffect(() => {
    if (state !== "planning") return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    const again = () => {
      timer = setTimeout(poll, pollDelay(attempt++));
    };
    // the next read is scheduled once the last one answered, so a slow API never has two in flight
    async function poll() {
      try {
        const next = await clientApi<Pick<ProposalOut, "state">>(`${apiPath}/proposals/${number}/state`);
        if (cancelled) return;
        if (next.state === "planning") again();
        else router.refresh();
      } catch (err) {
        if (cancelled) return;
        if (worthRetrying(err)) again();
        else setRefused(apiErrorRef.current(err));
      }
    }
    if (checks > 0) void poll();
    else again();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [apiPath, number, state, router, checks]);

  /** Runs re-plan or close and shows a failure beside them. It also throws it, for the close confirmation to know that
   * the proposal is still open and give the focus back to Close. */
  async function act(action: "plan" | "close") {
    if (busy) return;
    setBusy(action);
    setError(null);
    try {
      await clientApi(`${apiPath}/proposals/${number}/${action}`, { method: "POST" });
      router.refresh();
    } catch (err) {
      setError(apiError(err));
      throw err;
    } finally {
      setBusy(null);
    }
  }

  const stalled =
    refused && state === "planning" ? (
      <div className="formrow">
        {waiting.alert}
        <button
          className="btn sm"
          type="button"
          onClick={() => {
            setRefused(null);
            setChecks((n) => n + 1);
            focusHeading(); // the button goes with the message
          }}
        >
          {t("checkAgain")}
        </button>
      </div>
    ) : null;
  if (!canAct && stalled) return stalled;
  if (!canAct || state === "merged" || state === "closed") return null;
  return (
    <>
      {stalled}
      <div className="formrow">
        <button className="btn sm" type="button" onClick={() => act("plan").catch(() => {})} disabled={asking || busy === "close" || (!busy && state === "planning")} aria-busy={busy === "plan" || undefined}>
          {busy === "plan" ? <Orbit size={20} label={t("loading")} /> : null}
          <span>{busy === "plan" ? t("replanning") : t("replan")}</span>
        </button>
        {/* while Close asks, Re-plan waits: one question at a time; once closed the actions are gone, so the reader
            continues from the page's heading */}
        <ConfirmAction label={t("close")} why={t("closeWhy")} confirmLabel={t("closeConfirm")} busyLabel={t("closing")} onConfirm={() => act("close")} onAsking={setAsking} focusAfter={focusHeading} disabled={busy === "plan"} />
        {field.alert}
      </div>
    </>
  );
}

/** The proposal's title, made focusable for the moment it receives the reader. */
function focusHeading() {
  const heading = document.querySelector<HTMLElement>("main h2.title");
  if (!heading) return;
  heading.tabIndex = -1;
  heading.focus();
}
