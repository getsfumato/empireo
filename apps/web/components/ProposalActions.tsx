"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import type { ProposalOut } from "@/lib/api";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { FieldError } from "./FieldError";

/** Re-plan and close, and a poll while the plan runs: the page refreshes when the state settles. */
export function ProposalActions({ apiPath, number, state, canAct }: { apiPath: string; number: number; state: ProposalOut["state"]; canAct: boolean }) {
  const t = useTranslations("Proposals");
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
    setBusy(true);
    setError(null);
    try {
      await clientApi(`${apiPath}/proposals/${number}/${action}`, { method: "POST" });
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  if (!canAct || state === "merged" || state === "closed") return null;
  return (
    <div className="row" style={{ display: "flex", gap: ".6rem", alignItems: "center", flexWrap: "wrap" }}>
      <button className="btn sm" type="button" onClick={() => act("plan")} disabled={busy || state === "planning"} aria-busy={busy || undefined}>
        {t("replan")}
      </button>
      <button className="btn sm" type="button" onClick={() => act("close")} disabled={busy} aria-busy={busy || undefined}>
        {t("close")}
      </button>
      {error ? <FieldError id="proposal-action-error">{error}</FieldError> : null}
    </div>
  );
}
