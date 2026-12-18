"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import type { ProposalOut } from "@/lib/api";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { Orbit } from "./brand/Orbit";
import { useFieldError } from "./FieldError";

/** Re-plan and close, and a poll while the plan runs: the page refreshes when the state settles. */
export function ProposalActions({ apiPath, number, state, canAct }: { apiPath: string; number: number; state: ProposalOut["state"]; canAct: boolean }) {
  const t = useTranslations("Proposals");
  const router = useRouter();
  const [busy, setBusy] = useState<"plan" | "close" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const field = useFieldError(error);

  useEffect(() => {
    if (state !== "planning" && state !== "open") return;
    let cancelled = false;
    const timer = setInterval(async () => {
      try {
        const next = await clientApi<ProposalOut>(`${apiPath}/proposals/${number}`);
        if (!cancelled && next.state !== "planning" && next.state !== "open") {
          clearInterval(timer);
          router.refresh();
        }
      } catch {
        /* try again next tick */
      }
    }, 2500);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [apiPath, number, state, router]);

  async function act(action: "plan" | "close") {
    if (busy) return;
    setBusy(action);
    setError(null);
    try {
      await clientApi(`${apiPath}/proposals/${number}/${action}`, { method: "POST" });
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(null);
    }
  }

  if (!canAct || state === "merged" || state === "closed") return null;
  return (
    <div className="formrow">
      <button className="btn sm" type="button" onClick={() => act("plan")} disabled={busy === "close" || (!busy && state === "planning")} aria-busy={busy === "plan" || undefined}>
        {busy === "plan" ? <Orbit size={20} label={t("loading")} /> : null}
        <span>{busy === "plan" ? t("replanning") : t("replan")}</span>
      </button>
      <button className="btn sm" type="button" onClick={() => act("close")} disabled={busy === "plan"} aria-busy={busy === "close" || undefined}>
        {busy === "close" ? <Orbit size={20} label={t("loading")} /> : null}
        <span>{busy === "close" ? t("closing") : t("close")}</span>
      </button>
      {field.alert}
    </div>
  );
}
